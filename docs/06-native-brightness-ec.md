# 06 · Native brightness: the panel is dimmed through an EC byte, not through PWM

Supersedes the "investigation stops here" conclusion of [03](03-brightness-not-adjustable.md). Brightness is
adjustable on this machine now, natively, at the hardware level: no gamma table, no shade window, no userspace
daemon. The slider writes one byte of ACPI-mapped memory and the panel follows.

## Bottom line

The panel's backlight is not wired to the PCH PWM block, which is why patch2 could complete the whole PWM path
and change nothing. What the firmware actually dims is **byte `0xDF` of the ACPI operation region
`\_SB.PC00.LPCB.MB00`** — `OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100)`, so the byte sits at physical
`0xFE700BDF`. The OEM `_BCM` method writes exactly that byte. Because the region is `SystemMemory` and not
`EmbeddedControl`, ACPICA already maps it in this configuration and the driver can reach it with a plain
`IOMemoryDescriptor` — **no EC support kext is involved**, which matters on a board where nothing else provides
EC access.

## Logical anchor points

These are the fixed points the whole conclusion rests on. Each one was measured on this machine, in this order;
each one removed a possible explanation from the set. If you re-derive this work on another board, expect to
establish the same chain, not to copy the address.

| # | Anchor | Evidence | What it rules out |
|---|---|---|---|
| A1 | The panel ignores PCH PWM | duty 632→974 written to `0xC8258`, read back identical, `BXT_BLC_PWM_CTL` bit31 set, 349 backlight calls, `PP_CONTROL=0x67`, picture never moves | "the write is not landing" — it lands; the PWM block simply does not drive this backlight |
| A2 | The backlight byte exists in ACPI and belongs to the OEM | full ACPI dump from the vendor's own OS: `MB00` region, `MBDF` field at offset `0xDF`, referenced by the DSDT `_BCM` | "there is no firmware brightness channel" |
| A3 | The region is `SystemMemory`, not `EmbeddedControl` | the `OperationRegion` declaration itself | "you need `AppleACPIEC`/an EC driver first" |
| A4 | The mapping is reachable from the driver | probe build: `hasPtr=1 probe1=0x23 probe2=0x23` on the first backlight call | "mapping fails on this configuration" |
| A5 | Nothing in macOS writes that byte | brightness forced to 0.95 / 0.50 / 0.15 over three runs, byte stayed `35` every time | "some other driver, or a userspace daemon, is already driving it" |
| A6 | Writing the byte changes the light | first write build: boot came up **darker** because the byte had been left at 5% by the previous session; slider then moved the panel; `wrote=1 after==level` | "the byte is a copy, not the control" |
| A7 | The byte is a duty percentage with a real zero | slider at the bottom turned the backlight fully off | "there is a hardware floor to rely on" — there is none, the driver has to impose one |
| A8 | The EC ramps on its own | a single jump 0.10→0.90 (one write) still shows a visible fade | "the driver has to smooth the steps" — it does not; and the mapping can be linear |
| A9 | The OS value is `duty ≈ slider^4` | 20-point sample of the OS value against slider position (table below) | "pass the OS value through unchanged and the travel will feel even" |
| A10 | Automatic brightness was competing with the slider | `AppleLMUController` + `SMCLightSensor` (`IONameMatch=ACPI0008`): 1.0 pulled back to 0.72 within 5 s, 0.05 pulled back to 0.716; `DisplayBrightnessAuto=0` and `CBReasonForBrightnessChange="User Slider"` once disabled, then three steady points | "the driver is drifting" — the ambient-light manager was |

### Dead ends, closed

Each of these was tried on hardware and failed. Do not spend time re-testing them on this board.

| Attempt | Result |
|---|---|
| Write `0xC8250`/`0xC8254`/`0xC8258` (PCH PWM) | read back correct, panel does not react (A1) |
| Write `UTIL_PIN_CTL` `0x48400` = `0x81000000` | `ok=1`, read back identical, no reaction — the duty never leaves the PCH because this panel is not listening to it |
| Panel DPCD `0x722` (VESA backlight) | `0x702` bit1 = 0, `EDPAuxBacklight::probe` reports unsupported |
| `SSDT-PNLF` with `_BCM` (141 B and 205 B variants) | the driver never calls `_BCM`; slider does nothing |
| Evaluate ACPI / match `IOService` inside the brightness hot path | startup spinlock deadlock (fan to full, hot CPU corner) — the callout runs where that is not allowed; abandoned |
| Throttle writes to 20–25 ms ("merge the events") | already the natural cadence: a 61-event drag writes the EC 34 times in 705 ms, ~21 ms apart, and lands on the correct final value |

## The value chain

```
slider (0..1) → macOS brightness (0..65535)
              → invert the measured OS curve            → percent (0..100)
              → level = floor + (100 - floor) * pct/100 → byte 0xFE700BDF
              → EC ramps the panel backlight
```

Two details matter and both were measured, not guessed:

- the OS value is a PWM duty, so the curvature has to be removed before it means anything. Recovering slider
  position is a piecewise-linear inversion over these 20 samples (slider → OS value):

```
0.05 -> 655     0.30 -> 1859    0.55 -> 6390     0.80 -> 22824
0.10 -> 771     0.35 -> 2354    0.60 -> 8228     0.85 -> 29746
0.15 -> 957     0.40 -> 3020    0.65 -> 10650    0.90 -> 38930
0.20 -> 1180    0.45 -> 3883    0.70 -> 13684    0.95 -> 50571
0.25 -> 1441    0.50 -> 4980    0.75 -> 17497    1.00 -> 65403
```

- the floor is 3, because 0 is a real "off". The user's "darkest I would actually use" position measured as
  CSS 0.371 / OS value 2580, and `level=3` is that point. On this panel the resulting minimum is a dim but
  usable backlight; the slider can no longer black the screen out.

Slider travel after the mapping: every 0.05 of slider moves the EC ~5 points (0.05→7, 0.30→32, 0.55→56,
0.80→80, 1.00→100), which is what "each step the same size" means in practice.

## Process (how this was actually built and installed)

The patch set is not a redesign; it is four measured iterations, each one answering a specific question. If you
repeat this, keep the same shape — every step is reversible and every step produces evidence.

1. **Probe, read-only.** Map the byte, read it on the first backlight call, publish it. No writes. Answer:
   is the mapping reachable (A4), and is the byte being written by someone else (A5)?
2. **Write, behind a switch.** One write per brightness event, gated by a boot argument. Answer: does the light
   follow the byte (A6)? First boot came up dark because the byte was left at 5%: that is causality, not a bug.
3. **Floor.** `level = FLIP + (100 - FLOOR) * pct / 100`, floor configurable, gate removed. Answer: does the
   bottom of the slider stay usable (A7)?
4. **Linear feel.** Invert the OS curve, map slider percentage linearly, keep the old behaviour behind
   `-wexmap=0`. Answer: is the travel even (A9)?

Install discipline for every one of those (matters more than the code):

- build, then **self-check the artifact before touching the ESP**: `shasum`, and `strings` for the record names
  you expect to appear
- back up the live kext to `WhateverXe.kext.p<N>-<date>` and verify the backup's hash equals the live hash
- overwrite, then verify the installed hash equals the built hash
- reboot only when the previous steps all match; keep a known-good EFI on a USB stick
- after boot, read the record and compare the fields against what you predicted **before** touching the slider

## Reproducible actions

Apply, build, install:

```sh
WEX_SRC=/path/to/WhateverXe-0.9.0
python3 patches/apply_hand_patch.py               # patch1, panel light-up
python3 patches/apply_hand_patch2.py              # patch2, live period + CTL
python3 patches/apply_hand_patch3_ec_backlight.py # patch3, EC backlight + floor + linear map
cd "$WEX_SRC" && python3 tools/build.py --release
```

Read the record after boot:

```sh
ioreg -l -w0 | grep '"WEXMbdfWrite"'
# 10 little-endian uint64:
# schema hasPtr rawBrightness floor percent level before wrote after writes
# expect schema=4, hasPtr=1, wrote=1 on the first slider move, after==level
```

Move brightness from the shell (returns a real hardware change, not a gamma trick):

```python
import ctypes
ds = ctypes.CDLL('/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices')
ds.DisplayServicesSetBrightness(ctypes.c_uint32(499485824), ctypes.c_float(0.4))
```

A/B the mapping without rebuilding:

```
-wexmap=0     pass the raw OS duty through (the pre-linear behaviour)
-wexmap=1     inverted + linear (default)
-wexfloor=N   raise the minimum, N ≤ 90 (default 3)
-wexmbdf=1    do not write the byte at all; the record still appears, which makes the "is it this byte?" test
              trivial on new hardware
```

`499485824` above is `CGMainDisplayID()` for this configuration; read it at runtime rather than copying it.

### Re-deriving this on another machine

Do it in this order, without skipping:

1. **Prove the PWM path is dead there too.** If the panel does respond to `0xC8258` on that model, stop — use
   the upstream path and do not add an EC channel.
2. **Dump ACPI from the vendor OS** (RWEverything → ACPI tables → save all, on this machine saved as `.rw`).
   Find the operation region the firmware's brightness method writes. On this board it is `MB00` / `MBDF`.
   The absolute address is `region base + field offset`; confirm the region is `SystemMemory`, because
   `EmbeddedControl` needs an EC driver that may not exist under macOS.
3. **Probe before writing.** Map, read, publish, no writes. If the value is nonsense or the mapping fails four
   times, the address is wrong — do not write to it.
4. **Watch what the firmware does**, not what you assume: set brightness with the driver's gate disabled, and
   check whether the byte moves by itself (A5). If it moves, something else owns it and writing it is a fight,
   not a fix.
5. **Re-measure the OS curve on that machine** rather than reusing this table: the OS curve depends on the
   panel and the backlight object, and the floor depends on what the hardware does at 0.
6. Only then enable the write path, floor first, linearity second.

## What the record told us, and what still looks odd

Verified on the booted build (`6ebd18ae…`, schema 4):
`schema=4 hasPtr=1 floor=3 raw=6141 pct=54 level=55 before=61 wrote=1 after=55 writes=165` — the arithmetic
`3 + 97*54/100 = 55` holds, the write landed, and the panel followed.

Known behaviour that is not a defect:

- **The slider is slightly behind the panel.** The EC ramps between values, so the picture trails the byte by a
  fraction of a second. A kext-side fix does not exist: writing faster only queues targets the EC will ramp
  through anyway.
- **The byte survives a reboot.** If macOS shuts down at 5%, the next boot starts at 5% brightness (this is the
  A6 observation, now understood rather than surprising). The driver only rewrites it when the slider moves.
- **Automatic brightness resets itself to on after a reboot** and compresses the usable range; turning it off
  again is the workaround.
- **During the post-reboot "reopen your apps?" prompt the panel runs at its default mode** (2560×1600 has to be
  selected again *inside that prompt session*). This is not a regression: the prompt/login session is a separate
  display session and comes up with the default mode; once you answer it — or the timer expires — the desktop
  returns to the previously selected 2560×1600 on its own. Nothing to fix, and nothing to do with the backlight.

## Build notes for the release

The kext in the release is a clean replay: 0.9.0 + patch1 + patch2 + patch3, nothing else. One deliberate
difference from the build that was validated on hardware: the validated tree also carried two experiments that
turned out to be inert (a `UTIL_PIN_CTL` write and a one-shot AUX probe). They are not in the patch set, so the
replay is smaller and simpler, but **the replay itself has not been booted** — see the release notes for which
artifact is which.
