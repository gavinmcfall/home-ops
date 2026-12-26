"""Fit the Qt emulator inside the VNC desktop without reading any pixels."""
import ctypes as c
import re
import subprocess
import time

for _ in range(90):
    tree = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
    match = re.search(r'(0x[\da-f]+) "Android Emulator - lab:', tree)
    if match:
        time.sleep(1)
        x = c.CDLL("libX11.so.6")
        x.XOpenDisplay.restype = c.c_void_p
        display = c.c_void_p(x.XOpenDisplay(None))
        if not display.value:
            raise RuntimeError("X display unavailable")
        try:
            x.XMoveResizeWindow(display, int(match[1], 16), 24, 40, 720, 1280)
            x.XSync(display, 0)
        finally:
            x.XCloseDisplay(display)
        break
    time.sleep(1)
else:
    raise RuntimeError("Emulator window unavailable")
