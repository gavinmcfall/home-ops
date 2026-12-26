import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { inflateRawSync } from 'node:zlib';
import { pathToFileURL } from 'node:url';

const VERSION = 1;
const MiB = 1024 * 1024;
const MAX_APK = 256 * MiB;
const MAX_DEX = 64 * MiB;
const MAX_TOTAL = 128 * MiB;
const RULES = {
  play_integrity: ['Lcom/google/android/play/core/integrity/', 'com.google.android.play.core.integrity', 'requestIntegrityToken', 'com.google.android.play.core.integrity.protocol'],
  legacy_safetynet: ['Lcom/google/android/gms/safetynet/', 'SafetyNetClient', 'com.google.android.gms.safetynet'],
  root_detection: ['Lcom/scottyab/rootbeer/', 'com.scottyab.rootbeer'],
};
const hash = bytes => createHash('sha256').update(bytes).digest('hex');

export function scan(apk) {
  return inspect(apk,MAX_APK,MAX_TOTAL,20000);
}

// Only called by the lab for Play-installed APKs. The inbox retains its limits.
export function scanInstalled(apk) {
  return {...inspect(apk,384*MiB,384*MiB,50000),
    limits_mib:{apk:384,all_dex:384,each_dex:64},size_bytes:apk.length};
}

function inspect(apk,maxApk,maxTotal,maxEntries) {
  if (apk.length > maxApk) throw Error('APK exceeds size limit');
  let end = -1;
  for (let i = apk.length - 22; i >= Math.max(0, apk.length - 65557); i--) {
    if (apk.readUInt32LE(i) === 0x06054b50 && i + 22 + apk.readUInt16LE(i + 20) === apk.length) { end = i; break; }
  }
  if (end < 0) throw Error('ZIP end record missing');
  const count = apk.readUInt16LE(end + 10);
  const size = apk.readUInt32LE(end + 12);
  let cursor = apk.readUInt32LE(end + 16);
  if (apk.readUInt16LE(end + 4) || apk.readUInt16LE(end + 6) || apk.readUInt16LE(end + 8) !== count || count > maxEntries || cursor + size > end) throw Error('unsupported or invalid ZIP');
  const boundary = cursor + size;
  const matches = [];
  const warnings = [];
  let total = 0, dexCount = 0;
  for (let n = 0; n < count; n++) {
    if (cursor + 46 > boundary || apk.readUInt32LE(cursor) !== 0x02014b50) throw Error('invalid central directory');
    const flags = apk.readUInt16LE(cursor + 8);
    const method = apk.readUInt16LE(cursor + 10);
    const compressed = apk.readUInt32LE(cursor + 20);
    const raw = apk.readUInt32LE(cursor + 24);
    const nameLen = apk.readUInt16LE(cursor + 28);
    const next = cursor + 46 + nameLen + apk.readUInt16LE(cursor + 30) + apk.readUInt16LE(cursor + 32);
    const offset = apk.readUInt32LE(cursor + 42);
    if (next > boundary) throw Error('truncated directory');
    const name = apk.toString('utf8', cursor + 46, cursor + 46 + nameLen);
    cursor = next;
    if (!/^classes(?:[0-9]+)?\.dex$/.test(name)) continue;
    if (flags & 1 || raw > MAX_DEX || total + raw > maxTotal || ![0, 8].includes(method)) {
      warnings.push('Skipped unsupported or oversized DEX: ' + name); continue;
    }
    if (offset + 30 > apk.length || apk.readUInt32LE(offset) !== 0x04034b50) throw Error('invalid local ZIP header');
    const start = offset + 30 + apk.readUInt16LE(offset + 26) + apk.readUInt16LE(offset + 28);
    if (start + compressed > apk.length) throw Error('truncated DEX');
    const payload = apk.subarray(start, start + compressed);
    const dex = method === 0 ? payload : inflateRawSync(payload, { maxOutputLength: MAX_DEX });
    if (dex.length !== raw || dex.subarray(0, 4).toString() !== 'dex\n') throw Error('invalid DEX');
    total += dex.length;
    dexCount++;
    for (const [family, needles] of Object.entries(RULES)) {
      for (const needle of needles) if (dex.includes(Buffer.from(needle))) {
        matches.push({ family, indicator: needle, member: name });
      }
    }
  }
  if (!dexCount) warnings.push('No DEX inspected');
  const integrity = matches.some(m => m.family === 'play_integrity' || m.family === 'legacy_safetynet');
  return { schema_version: VERSION, sha256: hash(apk), classification: integrity ? 'integrity_indicators_found' : warnings.length ? 'incomplete' : 'no_static_integrity_indicators', enforcement: 'unknown', dex_count: dexCount, matches, warnings };
}

async function readLimited(file) {
  const st = await fs.stat(file);
  if (!st.isFile() || st.size > MAX_APK) throw Error('not a bounded regular file');
  return fs.readFile(file);
}

async function download(url) {
  const parsed = new URL(url);
  if (parsed.protocol !== 'https:' || parsed.username || parsed.password) throw Error('HTTPS URL required');
  const response = await fetch(parsed, { redirect: 'error', signal: AbortSignal.timeout(120000) });
  if (!response.ok || !response.body) throw Error('Download HTTP ' + response.status);
  const chunks = [];
  let size = 0;
  for await (const chunk of response.body) {
    size += chunk.length;
    if (size > MAX_APK) throw Error('Download too large');
    chunks.push(chunk);
  }
  return Buffer.concat(chunks, size);
}

async function main() {
  const data = process.env.DATA_DIR || '/data';
  const inbox = path.join(data, 'inbox');
  const results = path.join(data, 'results');
  await fs.mkdir(inbox, { recursive: true });
  await fs.mkdir(results, { recursive: true });
  const exists = async file => fs.access(file).then(() => true, () => false);
  const resultPath = sha => path.join(results, sha + '.v' + VERSION + '.json');
  let errors = 0, processed = 0;
  async function record(bytes, source, expected) {
    const sha = hash(bytes);
    if (expected && sha !== expected) throw Error('SHA-256 mismatch');
    const dest = resultPath(sha);
    if (await exists(dest)) return;
    const result = { ...scan(bytes), source, scanned_at: new Date().toISOString() };
    await fs.writeFile(dest + '.tmp', JSON.stringify(result, null, 2) + '\n');
    await fs.rename(dest + '.tmp', dest);
    processed++;
    console.log(sha, result.classification);
  }
  // Operator-controlled manifest only; no store credentials or discovery scraping.
  const manifest = path.join(data, 'sources.json');
  if (await exists(manifest)) {
    const entries = JSON.parse(await fs.readFile(manifest, 'utf8'));
    if (!Array.isArray(entries)) throw Error('sources.json must be an array');
    const cursorFile = path.join(data, 'sources.cursor');
    const saved = Number(await fs.readFile(cursorFile, 'utf8').catch(error => {
      if (error.code === 'ENOENT') return 0;
      throw error;
    }));
    const start = Number.isSafeInteger(saved) && saved >= 0 && saved < entries.length ? saved : 0;
    let downloads = 0;
    for (let offset = 0; offset < entries.length && downloads < 10; offset++) {
      const index = (start + offset) % entries.length;
      const entry = entries[index];
      try {
        if (!/^[a-f0-9]{64}$/.test(entry.sha256) || typeof entry.package !== 'string') throw Error('package and lowercase SHA-256 required');
        if (await exists(resultPath(entry.sha256))) continue;
        // Advance before fetching so even an interrupted job yields to the next source.
        await fs.writeFile(cursorFile + '.tmp', String((index + 1) % entries.length));
        await fs.rename(cursorFile + '.tmp', cursorFile);
        downloads++;
        await record(await download(entry.url), { kind: 'operator_url', package_claim: entry.package, version_claim: entry.version || null }, entry.sha256);
      } catch (e) { errors++; console.error('Download failed:', e.message); }
    }
  }
  for (const entry of await fs.readdir(inbox, { withFileTypes: true })) {
    if (!entry.isFile() || !entry.name.toLowerCase().endsWith('.apk')) continue;
    try { await record(await readLimited(path.join(inbox, entry.name)), { kind: 'local', filename: entry.name }); }
    catch (e) { errors++; console.error('Scan failed:', entry.name, e.message); }
  }
  console.log(JSON.stringify({ processed, errors }));
  if (errors) process.exitCode = 1;
}
if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) main().catch(e => { console.error(e.message); process.exitCode = 1; });
