#!/bin/bash
set -euo pipefail
umask 077
dest=/state/native-v1
if [[ ! -f "$dest/novnc/.installed" ]]; then
  mkdir -p "$dest/novnc"
  curl -fsSL --proto '=https' --retry 3 https://codeload.github.com/novnc/noVNC/tar.gz/refs/tags/v1.7.0 -o /tmp/novnc.tgz
  echo 'b1003a11b6e6e8d8f7f5e5586daae7f8ca651d8aee0aa155ff9ac841c48f52c6  /tmp/novnc.tgz' | sha256sum -c -
  tar xzf /tmp/novnc.tgz --strip-components=1 -C "$dest/novnc"
  touch "$dest/novnc/.installed"
fi
if test -f "$dest/.complete"; then exit 0; fi
work=$(mktemp -d /tmp/desktop.XXXXXXXX)
trap 'rm -rf -- "$work"' EXIT
cd "$work"
mkdir -p lists/partial archives/partial "$dest"
sed 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources > desktop.sources
opts=(-o Dir::Etc::sourcelist="$work/desktop.sources" -o Dir::Etc::sourceparts=- -o Dir::State::lists="$work/lists" -o Dir::Cache::archives="$work/archives" -o Dir::Log="$work" -o Acquire::Languages=none -o Acquire::Retries=3)
opts+=(-o Debug::NoLocking=true)
apt-get "${opts[@]}" update
apt-get "${opts[@]}" -y --no-install-recommends --download-only install tigervnc-standalone-server x11-xkb-utils xkb-data x11-utils libpulse0 libnss3 libdrm2 libxi6 libdbus-1-3 libxkbfile1 libxkbcommon-x11-0 libx11-xcb1 libgl1 libegl1 libxrandr2 libxcomposite1 libxtst6 libxdamage1 libxfixes3 libxcursor1 libxinerama1 libsm6 libice6 libfontconfig1 libasound2 node-ws
for pkg in archives/*.deb; do dpkg-deb -x "$pkg" "$dest"; done
touch "$dest/.complete"
