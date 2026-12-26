"""Ask only the emulator's Extended Controls window to close."""
import ctypes as c
import os
import re
import subprocess

os.environ["DISPLAY"] = ":91"
tree = subprocess.check_output(["xwininfo", "-root", "-tree"], text=True)
for line in tree.splitlines():
    if '"Extended Controls' not in line or '"qemu-system-x86_64"' not in line:
        continue
    match = re.match(r'\s*(0x[\da-f]+) ', line)
    if not match:
        continue
    window = int(match[1], 16)
    x = c.CDLL("libX11.so.6")
    x.XOpenDisplay.restype = c.c_void_p
    d = c.c_void_p(x.XOpenDisplay(None))
    if not d.value:
        raise RuntimeError("Display unavailable")
    event = (c.c_long * 24)()
    event[0] = 33  # ClientMessage on Linux x86_64
    event[3] = d.value
    event[4] = window
    event[5] = x.XInternAtom(d, b"WM_PROTOCOLS", 0)
    event[6] = 32
    event[7] = x.XInternAtom(d, b"WM_DELETE_WINDOW", 0)
    x.XSendEvent(d, window, 0, 0, c.byref(event))
    x.XSync(d, 0)
    x.XCloseDisplay(d)
    print("Close requested")
