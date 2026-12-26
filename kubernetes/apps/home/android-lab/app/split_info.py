"""Inspect ZIP directory metadata only. Never extract members."""
import io
import json
import re
import sys
import zipfile


def describe(stream):
    with zipfile.ZipFile(stream) as archive:
        entries = archive.infolist()
        names = {entry.filename for entry in entries}
        if (not entries or len(entries) > 20000 or len(names) != len(entries)
                or "AndroidManifest.xml" not in names
                or any(e.flag_bits & 1 for e in entries)):
            return None
        libraries = 0
        resources = False
        for name in names:
            if ".." in name.split("/") or name.lower().endswith((".dex", ".apk", ".jar", ".zip")):
                return None
            if re.fullmatch(r"lib/[^/]+/[^/]+\.so", name):
                libraries += 1
            elif name == "resources.arsc" or name.startswith("res/"):
                resources = True
            elif name not in {"AndroidManifest.xml", "stamp-cert-sha256"} and not name.startswith("META-INF/"):
                return None
        if not libraries and not resources:
            return None
        return {"kind": "native_config" if libraries else "resource_config",
                "native_libraries": libraries}


if __name__ == "__main__":
    try:
        print(json.dumps(describe(io.BytesIO(sys.stdin.buffer.read()))))
    except (ValueError, OSError, zipfile.BadZipFile, NotImplementedError):
        print("null")
