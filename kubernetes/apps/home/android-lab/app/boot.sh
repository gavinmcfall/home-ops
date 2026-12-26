#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME"
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$PATH"
export XDG_RUNTIME_DIR=/tmp/android-runtime
mkdir -p "$ANDROID_HOME" "$XDG_RUNTIME_DIR" .android/avd/lab.avd
chmod 700 "$XDG_RUNTIME_DIR"
# This single-replica Recreate deployment owns the AVD. Container restarts
# preserve both the emptyDir and stale PID files from the previous process.
exec 9>"$HOME/.android/avd/lab.worker.lock"
flock -n 9 || exit 1
if pgrep -f '^([^ ]*/)?(qemu-system-|Xtigervnc)' >/dev/null; then exit 1; fi
for lock in .android/avd/lab.avd/{hardware-qemu.ini,multiinstance}.lock /tmp/.X91-lock /tmp/.X11-unix/X91 "$XDG_RUNTIME_DIR/vnc.sock"; do
  if [[ -f "$lock" || -S "$lock" ]]; then mv -- "$lock" "$lock.previous"; fi
done
install_zip() {
  local archive=$1 checksum=$2 dest=$3 folder=$4
  local parent="$ANDROID_HOME/$dest"
  if [[ -f "$parent/$folder/.installed-$checksum" ]]; then return; fi
  mkdir -p "$parent"
  echo "Installing $archive"
  curl -fsSL --proto '=https' --retry 4 --max-time 1200 "https://dl.google.com/android/repository/$archive" -o sdk.zip
  echo "$checksum  sdk.zip" | sha1sum -c -
  unzip -oq sdk.zip -d "$parent"
  touch "$parent/$folder/.installed-$checksum"
  rm sdk.zip
}
install_zip platform-tools_r37.0.3-linux.zip e1579b288a7ae4e9bc28dedec6a154d78b3c04ed . platform-tools
install_zip emulator-linux_x64-16970787.zip 5f7314368fc6c05c937f6991bb4106214dc389e7 . emulator
install_zip sys-img/google_apis_playstore/x86_64-35_r09.zip 2f0054868e6aab3c098acd3decba17a82aed4176 system-images/android-35/google_apis_playstore x86_64
cat > .android/avd/lab.ini <<EOF
avd.ini.encoding=UTF-8
path=$HOME/.android/avd/lab.avd
target=android-35
EOF
cat > .android/avd/lab.avd/config.ini <<EOF
AvdId=lab
avd.ini.displayname=Play Lab
PlayStore.enabled=true
abi.type=x86_64
hw.cpu.arch=x86_64
hw.cpu.ncore=4
hw.ramSize=3072
hw.keyboard=yes
hw.lcd.width=720
hw.lcd.height=1280
hw.lcd.density=320
hw.gpu.enabled=yes
hw.gpu.mode=swiftshader
disk.dataPartition.size=10G
image.sysdir.1=system-images/android-35/google_apis_playstore/x86_64/
tag.id=google_apis_playstore
tag.display=Google Play
EOF
d=/state/native-v1
export PATH="$PATH:$d/usr/bin"
export LD_LIBRARY_PATH="$d/usr/lib/x86_64-linux-gnu:$d/usr/lib/x86_64-linux-gnu/pulseaudio:$d/lib/x86_64-linux-gnu"
export DISPLAY=:91 QT_QPA_PLATFORM=xcb QT_X11_NO_MITSHM=1
export LIBGL_ALWAYS_SOFTWARE=1 LIBGL_DRIVERS_PATH="$d/usr/lib/x86_64-linux-gnu/dri"
export __EGL_VENDOR_LIBRARY_FILENAMES="$d/usr/share/glvnd/egl_vendor.d/50_mesa.json"
export XDG_DATA_DIRS="$d/usr/share:/usr/share"
Xtigervnc "$DISPLAY" -geometry 840x1380 -depth 24 -nolisten tcp -localhost yes -rfbport -1 -rfbunixpath "$XDG_RUNTIME_DIR/vnc.sock" -SecurityTypes None -AlwaysShared -SendCutText=0 -AcceptCutText=0 -desktop 'Play Lab' &
display=$!
for i in {1..80}; do
  if xdpyinfo >/dev/null 2>&1; then break; fi
  sleep 0.25
done
xdpyinfo >/dev/null
adb start-server
emulator -avd lab -no-audio -no-boot-anim -no-snapshot -no-metrics -gpu swiftshader -accel on -camera-back none -camera-front none &
vm=$!
python3 /lab/fit-window.py &
trap 'adb emu kill || kill "$vm" 2>/dev/null || true; wait "$vm" || true; exit 0' TERM INT
node /lab/native.mjs &
console=$!
python3 -u /lab/manager.py worker &
worker=$!
wait -n "$vm" "$console" "$worker" "$display" || true
exit 1
