# APK integrity inventory (draft MVP)

A compatibility research tool for Android devices without Play certification. This is a static evidence inventory, not an integrity bypass and not a compatibility verdict.

## Data flow

Operator-provided APKs or an authorized HTTPS download manifest → bounded ZIP/DEX scan → versioned, SHA-256-keyed JSON evidence records on Ceph. No APK is executed; downloaded bytes are not retained. The existing app-template image pin is reused from rom-ingest. No service, route or public endpoint is created.

The scheduled job starts suspended. Review source permissions, render and validate the manifests, then seed the data PVC and run a manual job before enabling. Do not commit source credentials or private APKs.

Inputs on the data PVC:
- inbox/: authorized standalone APKs owned or supplied by the operator.
- sources.json: optional operator-controlled JSON array of objects with `package`, `version` (optional), `url` (direct HTTPS APK URL), and `sha256` (expected lowercase SHA-256). Use sources that permit automated downloads; redirects are not followed. Treat this file as trusted configuration, not public input. Each run attempts up to ten downloads, skipping existing results and visiting each entry at most once. Failed attempts count toward the limit and cause a nonzero exit.
- sources.cursor: zero-based index of the next manifest entry. The scanner saves it before each attempt and wraps around at the end. A missing or out-of-range cursor restarts at the first entry.
- results/: JSON results, one per unique APK hash and scanner schema version. Package/version fields from the manifest are explicitly claims, not verified APK metadata.

Classification: integrity_indicators_found, no_static_integrity_indicators, incomplete. Root-detection indicators are recorded separately in matches. Every result has enforcement: unknown. SDK presence may be unused; obfuscation, native code, dynamic loading, server enforcement, split APKs and other mechanisms can escape this scan. No negative result establishes compatibility.

Limits: 256 MiB per APK, 64 MiB per DEX, 128 MiB total inflated DEX per APK. Reads in memory, never extracts arbitrary paths. The source file and local inbox must be operator-controlled.

## Next work before a public catalogue

1. Select and verify a provider that explicitly permits bulk access; no assumption that a complete Play Store mirror exists. Implement provider-specific paging, rate limits, retry/backoff and package/version discovery. Current manifest-based acquisition is not a crawler.
2. Use a dedicated Android parser to verify package/version, signing certificate lineage and split-APK composition. Add stronger call-site evidence with controlled benign fixtures and a representative set of authorized APKs.
3. Record manual or automated device tests on certified and uncertified hardware, distinguishing integrity-dependent blocking from unrelated failures and preserving app/version/device context.
4. Aggregate evidence into a searchable, versioned SQLite or public metadata-only catalogue. A Cloudflare frontend can consume sanitized evidence later without serving APKs.
5. Validate app-template rendering, storage sizing, service account restrictions and network egress rules in the target cluster. Then unsuspend after a manual job succeeds.

## Local smoke test

From this directory, run `python3 test_scan.py` (Node and Python required). Mock HTTP responses test queue rotation and deduplication without network access. Synthetic ZIPs include only mock DEX strings; this is a test of marker detection, not real-world enforcement or APK validity.
