import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

scanner = Path(__file__).parent / "app/resources/scan.mjs"
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    inbox = root / "inbox"
    inbox.mkdir()
    for name, content in {
        "positive": b"dex\n035\0Lcom/google/android/play/core/integrity/IntegrityManager;",
        "negative": b"dex\n035\0nothing",
        "root": b"dex\n035\0Lcom/scottyab/rootbeer/RootBeer;",
    }.items():
        with zipfile.ZipFile(inbox / (name + ".apk"), "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("classes.dex", content)
    env = dict(os.environ, DATA_DIR=temp)
    subprocess.run(["node", str(scanner)], env=env, check=True)
    reports = {r["source"]["filename"]: r for f in (root / "results").glob("*.json")
               if (r := json.loads(f.read_text()))}
    assert reports["positive.apk"]["classification"] == "integrity_indicators_found"
    assert reports["negative.apk"]["classification"] == "no_static_integrity_indicators"
    assert reports["root.apk"]["matches"][0]["family"] == "root_detection"
    assert all(r["enforcement"] == "unknown" for r in reports.values())
    again = subprocess.check_output(["node", str(scanner)], env=env, text=True)
    assert json.loads(again.splitlines()[-1])["processed"] == 0
    (inbox / "malformed.apk").write_bytes(b"not a zip")
    assert subprocess.run(["node", str(scanner)], env=env).returncode == 1
print("Smoke tests passed")

# The larger installed-build profile must not change limits for the inbox.
with tempfile.TemporaryDirectory() as temp:
    sample=Path(temp)/"large.apk"
    with zipfile.ZipFile(sample,"w",zipfile.ZIP_DEFLATED) as z:
        for name in ("classes.dex","classes2.dex","classes3.dex"):
            z.writestr(name,b"dex\n"+bytes(44*1024*1024))
    script="""
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const {scan,scanInstalled}=await import(process.argv[1]);
const apk=readFileSync(process.argv[2]);
assert.equal(scan(apk).dex_count,2);
assert.equal(scanInstalled(apk).dex_count,3);
assert.equal(scanInstalled(apk).limits_mib.each_dex,64);
"""
    subprocess.run(["node","--input-type=module","-e",script,scanner.resolve().as_uri(),str(sample)],check=True)

# Simulate a persistent outage ahead of a good source, across separate jobs.
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    fixture = root / "fixture.apk"
    with zipfile.ZipFile(fixture, "w") as archive:
        archive.writestr("classes.dex", b"dex\n035\0nothing")
    digest = hashlib.sha256(fixture.read_bytes()).hexdigest()
    entries = [
        {"package": f"test.app{i}", "url": f"https://example.invalid/{i}",
         "sha256": digest if i == 10 else f"{i:064x}"}
        for i in range(11)
    ]
    (root / "sources.json").write_text(json.dumps(entries))
    mock = root / "mock.mjs"
    mock.write_text("""
import { readFileSync } from 'node:fs';
globalThis.fetch = async url => {
  console.log('attempt', url.pathname);
  return url.pathname === '/10'
    ? new Response(readFileSync(new URL('./fixture.apk', import.meta.url)))
    : new Response(null, {status: 503});
};
""")

    def run_batch(expected, processed):
        run = subprocess.run(
            ["node", "--import", mock.as_uri(), str(scanner)],
            env=dict(os.environ, DATA_DIR=temp), capture_output=True, text=True,
        )
        assert run.returncode == 1, run.stderr
        lines = run.stdout.splitlines()
        attempts = [line for line in lines if line.startswith("attempt ")]
        assert attempts == [f"attempt /{i}" for i in expected], attempts
        assert json.loads(lines[-1]) == {"processed": processed, "errors": 10 - processed}

    run_batch(range(10), 0)
    run_batch([10, *range(9)], 1)
    assert (root / "results" / f"{digest}.v1.json").exists()
    run_batch([9, *range(9)], 0)
print("Queue tests passed")
