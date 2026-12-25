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
