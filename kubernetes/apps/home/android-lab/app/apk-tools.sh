#!/bin/bash
set -euo pipefail
umask 077
dest=/state/apk-tools-v1
if test -f "$dest/.ready35"; then exit 0; fi
work=$(mktemp -d /tmp/apk-tools.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p lists/partial archives/partial "$dest"
sed 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources > desktop.sources
opts=(-o Dir::Etc::sourcelist="$work/desktop.sources" -o Dir::Etc::sourceparts=- -o Dir::State::lists="$work/lists" -o Dir::Cache::archives="$work/archives" -o Dir::Log="$work" -o Acquire::Languages=none -o Acquire::Retries=3)
opts+=(-o Debug::NoLocking=true)
apt-get "${opts[@]}" update
apt-get "${opts[@]}" -y --no-install-recommends --download-only install openjdk-17-jre-headless
for pkg in archives/*.deb; do dpkg-deb -x "$pkg" "$dest"; done
cd "$dest"
jvm=usr/lib/jvm/java-17-openjdk-amd64
while IFS= read -r -d "" file; do
  path=$(readlink "$file")
  if [[ "$path" == /etc/java-17-openjdk/* ]]; then
    ln -sfn "$dest$path" "$file"
  fi
done < <(find "$jvm" -type l -print0)
python3 - <<'PY'
import hashlib, io, urllib.request, zipfile
from pathlib import Path
with urllib.request.urlopen('https://dl.google.com/android/repository/build-tools_r35_linux.zip', timeout=90) as response:
    data=response.read(62000000)
if hashlib.sha256(data).hexdigest()!='bd3a4966912eb8b30ed0d00b0cda6b6543b949d5ffe00bea54c04c81e1561d88':
    raise ValueError('Unexpected Android build tools')
with zipfile.ZipFile(io.BytesIO(data)) as archive:
    Path('signer35.jar').write_bytes(archive.read('android-15/lib/apksigner.jar'))
PY
"$jvm/bin/java" -Xmx128m -jar signer35.jar version
touch "$dest/.ready35"
