#!/usr/bin/env python3
# 读取 WEX 面板/背光诊断属性（含本次手搓新增的属性）
import subprocess, plistlib, sys

raw = subprocess.run(["ioreg", "-a", "-l", "-n", "IGPU"], capture_output=True).stdout
pl = plistlib.loads(raw)

def walk(n):
    yield n
    for c in n.get("IORegistryEntryChildren", []) or []:
        yield from walk(c)

rows = {}
for n in walk(pl):
    for k, v in n.items():
        if not isinstance(k, str):
            continue
        if any(s in k for s in ("Panel", "Backlight", "EDP", "LightUp", "PWM", "MTL", "ADLS", "TGL", "WhateverXe")):
            rows.setdefault(k, v)

def show(k, v):
    if isinstance(v, bytes):
        import struct
        if len(v) % 8 == 0:
            vals = struct.unpack("<%dq" % (len(v) // 8), v)
            print(f"{k} = {list(vals)}")
        elif len(v) % 4 == 0:
            vals = struct.unpack("<%dI" % (len(v) // 4), v)
            print(f"{k} = {[hex(x) for x in vals]}")
        else:
            print(f"{k} = {v.hex()}")
    else:
        print(f"{k} = {v}")

NEW = ["WEXPanelTimingCall", "WEXPanelTimingReject", "WEXPanelTimingLast",
       "WEXPanelPowerSnapshot", "WEXPanelPWMCapture", "WEXPanelPWMTargetReject",
       "WEXLightUpEDPRecord", "WEXBacklightRecord"]
print("===== hand-rolled diagnostics =====")
for k in NEW:
    if k in rows:
        show(k, rows[k])
    else:
        print(f"{k} = <missing>")
print()
print("===== baseline =====")
for k in sorted(rows):
    if k not in NEW:
        show(k, rows[k])
