# whateverxe-rpl-hx

English | [中文](README_CN.md)

Source-level patches that make the internal eDP panel light up on Raptor Lake-HX laptops running macOS, on top of [WhateverXe](https://github.com/b00t0x/WhateverXe) 0.9.0.

| Platform | OS | State |
|---|---|---|
| i7-13650HX (RPL-HX) + UHD iGPU, eDP panel 2560×1600 | macOS 26.7.5 Tahoe (25G450) | Panel lit, HiDPI correct, Metal active; **brightness adjustable natively** through the firmware's EC channel |

## Upstream project

| Item | Detail |
|---|---|
| Project | [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe) — a Lilu plugin derived from [WhateverGreen](https://github.com/acidanthera/WhateverGreen), adapting Apple's graphics drivers for selected Intel Xe-LP integrated GPUs |
| Version used | **0.9.0** (tag `0.9.0`, commit `6a92835`) — the patch search strings target this release only |
| Companion packages | [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics) 0.4.6 (framebuffer/accelerator payload), [AMFIAnchor](https://github.com/b00t0x/AMFIAnchor) + injector |
| Framework | [acidanthera/Lilu](https://github.com/acidanthera/Lilu) ≥ 1.7.2, loaded before WhateverXe |
| Build SDK | [acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK) |
| Upstream coverage | Tiger Lake-U, Alder Lake-N/H/P/S and Raptor Lake-U verified; **Alder Lake-HX and Raptor Lake-S/HX internal eDP sit under "expected to work, not yet tested on hardware"** — this repo is one data point filling that gap |
| License | BSD-3-Clause (`Copyright (c) 2018, vit9696`), retained verbatim |

This repository contains **only** patches, scripts, documentation and a reference config. It does not redistribute upstream source or binaries.

## Why this patch set exists

Upstream gates panel power on a successful PWM capture:

```cpp
if (!adlsCapturePanelPWM(controller)) return kIOReturnNotReady;   // vetoes the whole light-up sequence
```

`adlsCapturePanelPWM` requires fuse register `0x42000` bit24 (`0x01000000`). On RPL-HX that register reads **`0x8C000000`** — bit24 clear — so the condition can never be true, the native `LightUpEDP` sequence never runs, and the panel never gets power. Black screen, no backlight.

Full analysis: [`docs/00-root-cause-panel-black.md`](docs/00-root-cause-panel-black.md).

### What the patches change

| # | Where | Kind | Change |
|---|---|---|---|
| p1-1 | `tglApplyPanelTiming` | diagnostics (behaviour-neutral) | one `return` split into 24 observable gates → `WEXPanelTimingReject` |
| p1-2 | new `tglPanelPowerSnapshot` | diagnostics (read-only) | samples PP_STATUS/PP_CONTROL/PWM before and after light-up |
| p1-3 | `adlsPanelPWMTarget` | diagnostics (behaviour-neutral) | 16 gates split, failures published as `WEXPanelPWMTargetReject` |
| p1-4 | `adlsCapturePanelPWM` | diagnostics | publishes raw wells/fuse/period/control as `WEXPanelPWMCapture` |
| **p1-5** | `wrapADLSLightUpEDP` | **behaviour change** | failed PWM capture no longer vetoes light-up; degrades to native, records `WEXLightUpEDPRecord` |
| **p1-6** | `wrapADLSPanelBacklight` | **behaviour change** | failed duty computation falls back to the native backlight handler instead of `kIOReturnNotReady` |
| **p2-1** | `adlsCapturePanelPWM` | **behaviour change** | trusts a valid live period; the fuse bit becomes fallback only |
| **p2-2** | `wrapADLSPanelBacklight` | **behaviour change** | sets `BXT_BLC_PWM_CTL` bit31 when unset before writing duty; records call number and read-back |
| **p3-1** | `wrapADLSPanelBacklight` | **behaviour change** | drives the real backlight channel: writes the firmware's ACPI `MB00` byte (physical `0xFE700BDF`), which is what the OEM `_BCM` uses. Imposes a floor so the slider cannot switch the backlight off, and inverts the OS duty curve so every slider step is the same size. Publishes `WEXMbdfWrite` |
| p3-2 | `tests/fixtures/boot_argument_names.json` | registry | registers `-wexmbdf`, `-wexfloor`, `-wexmap` so upstream's boot-argument namespace test keeps passing |

Two variants ship as separate releases:

- **`v0.1.0-lit`** — patch1 only. Panel lit, acceleration active, backlight at panel default.
- **`v0.1.0-smooth`** — patch1 + patch2. Same display state plus the completed PWM write path; still no adjustable brightness.
- **`v0.2.0-brightness`** — patch1 + patch2 + patch3. Adds the working native brightness channel with floor and
  linear slider feel.

## Configuration: what carries over, what does not

### Same machine (FX607JV) — confirmed working

Verified on this hardware, safe to copy verbatim:

| Item | Value | Status |
|---|---|---|
| `Kernel > Add` order | Lilu → WhateverXe → AMFIAnchor injector | confirmed |
| boot-args | `keepsyms=1 nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth nvrmacpibl=1 -vi2c-force-polling -allow3d -disablegfxfirmware -igfxdvmt` | confirmed (no `debug=0x100`) |
| `csr-active-config` | `03080000` | confirmed |
| SMBIOS | `MacBookPro16,2` | confirmed |
| DVMT | 60 MB fixed → needs `-igfxdvmt` + `framebuffer-stolenmem=0000C003` | confirmed |
| patch1 result | panel 2560×1600 lit, Metal active, `PP_STATUS=0x80000008`, `PP_CONTROL=0x67` | confirmed |

### Other machines — theoretical, path-proven

Same code path, plausible, **never tested on other hardware**:

| Item | Reasoning | Status |
|---|---|---|
| Other RPL-HX laptops with eDP internal panels | same fuse behaviour on the same silicon family, same `adlsCapturePanelPWM` path | theoretical |
| patch1's degrade-to-native policy on any RPL-HX | the native sequence powers the panel without WEX, so removing the veto is not panel-specific | theoretical |
| patch2's live-period acceptance | depends on firmware/donor programming a valid `0xC8254`; if a machine boots with period 0, patch2 falls back to the fuse gate and behaves like patch1 | theoretical |
| RPL-S / ADL-HX internal panels | upstream lists them untested; our evidence does not extend there | theoretical |

### Must be redone per machine

Do not copy these across models:

| Item | Why |
|---|---|
| `framebuffer-stolenmem` / DVMT handling | depends on the BIOS DVMT setting (96 MB needs neither) |
| Panel wiring (ddi, VBT, link rate) | comes from the machine's own VBT; wrong mapping lights nothing or the wrong display |
| `-vi2c-force-polling`, touchpad/I2C, audio layout | board-specific devices, out of scope here |
| USB port map | separate concern (Tahoe port-table rules, per-controller 15-port limit) — deliberately **not** part of this repo |
| SMBIOS serial/MLB/UUID | `MacBookPro16,2` still applies to RPL-HX, but the identity values must be your own |

## Current results

Panel `MNG007DA5-1` (CSOT T3), 2560×1600, HiDPI scaling correct, Metal device available, smoothness comparable to the discrete-GPU era (subjective, unmeasured).

| Register | Value | Meaning |
|---|---|---|
| `PP_STATUS` (`0xC7200`) | `0x80000008` | panel power sequencing complete |
| `PP_CONTROL` (`0xC7204`) | `0x67` | power on + backlight enable |
| `PWM FREQ` (`0xC8254`) | 17777 (lit) / 19200 (smooth) | ~1000 Hz, programmed by the donor |
| `PWM CTL` (`0xC8250`) | `0` (lit) / `0x80000000` (smooth) | master enable |
| `fuse` (`0x42000`) | `0x8C000000` | bit24 = 0, upstream gate permanently false |
| ACPI `MB00` byte (`0xFE700BDF`) | 3..100, follows the slider | the channel that actually dims this panel |

Brightness, after patch3 (measured on hardware):

| Fact | Value |
|---|---|
| Source of the value | ACPI `OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100)`, byte `0xDF` — the same byte the OEM `_BCM` writes |
| Reaching it | `IOMemoryDescriptor::withPhysicalAddress` — the region is `SystemMemory`, so no EC kext is needed |
| Minimum | `level=3` (slider 0.371 / OS value 2580 was the "darkest usable" point); 0 would be a real backlight-off |
| Maximum | `level=100`, indistinguishable from the vendor OS at full brightness |
| Feel | slider percentage mapped linearly, ~5 EC points per 0.05 of travel |
| Lag | the EC ramps internally, so the picture trails the byte slightly; nothing the driver can do about it |

Build and test status:

| Check | Result |
|---|---|
| Clean 0.9.0 + patch1 build | passes, ~1.98 MB kext; differs from the historical build by 17 bytes (LC_UUID + version string) |
| Clean 0.9.0 + patch1 + patch2 build | passes; 328 bytes off the historical build, not chased to byte equality |
| Clean 0.9.0 + patch1 + patch2 + patch3 build | passes, `e0ce6eae…` (1,984,672 B); this replay has **not** been booted — the booted and validated build is `6ebd18ae…`, which additionally carries two proven-inert experiments |
| Patch replay | patch1+patch2+patch3 applies cleanly to a fresh 0.9.0 checkout; every replacement asserts a single match |
| Upstream `tools/test.py` | baseline (clean 0.9.0) 229 passed / 0 failed; after patch1+patch2 227 passed / 2 failed; after patch3 still **227 passed / 2 failed** — patch3 adds no new failures because its boot arguments are registered in the fixture |
| Brightness on hardware | slider moves the panel, floor holds at 3, record `schema=4 … level=55 after=55 wrote=1` |
| Real hardware | FX607JV / RPL-HX / Tahoe 26.7.5 — see table above |

## Current bugs and limitations

Ordered by how likely you are to hit them.

1. **The slider trails the picture by a fraction of a second.** The EC ramps between values on its own (a single
   large write still fades visibly), so the panel is always a little behind the byte. Measured on this machine:
   one write costs 0.07 ms, a 61-event drag writes 34 times in 705 ms and lands on the right final value — the
   driver is not the slow part, and writing faster would only queue targets the EC ramps through anyway.
   Tracked with the rest in [#2](https://github.com/xqxbf/whateverxe-rpl-hx/issues/2).
2. **The brightness byte survives a reboot.** If the machine shuts down at 5% the next boot starts at 5%; the
   driver only rewrites the byte when the slider moves. Expected behaviour of the channel, not a bug.
3. **Automatic brightness turns itself back on after a reboot** (`DisplayBrightnessAuto=1` again) and compresses
   the usable range — it holds the slider below full and fights deliberate settings. Turn it off; with it on, the
   top of the range is unreachable.
4. **Right after a hard reboot the panel is at its default mode — expected, not a bug.** The "reopen your apps?"
   prompt runs in its own display session with the default mode; answer it or let the timer run out and the desktop
   comes back at the previously selected 2560×1600 by itself. Note it because it looks like a resolution reset at
   first glance.
5. **Two upstream unit tests fail by design.** `adls_panel_pwm` and `display13_panel_runtime` assert the behaviour
   this project intentionally removes. Not a regression — do not "fix" them by editing the tests.
6. **Rebuilt binaries are not byte-identical to the releases** (patch1+patch2 differs by 328 bytes). Record your
   own `shasum`; never treat hash equality as verification.
7. **The reference config cannot boot as-is.** `MLB`/`ROM`/`SystemSerialNumber`/`SystemUUID` are placeholders and
   that state has never been boot-tested.
8. **Single machine validated, and display wake is flaky on this path.** No external display, no Thunderbolt output.
   Doze → wake is a coin flip: **3 of 14 wakes** came back to a black screen, with three different failure
   signatures, all inside `AppleIntelTGLGraphicsFramebuffer`'s wake re-init and none of them retried.
   The patches here do not touch the wake path and upstream already reports the same symptom class
   ([#399](https://github.com/b00t0x/WhateverXe/issues/399), [#343](https://github.com/b00t0x/WhateverXe/issues/343)).
   Logs, statistics and the capture procedure: [#1](https://github.com/xqxbf/whateverxe-rpl-hx/issues/1).
9. **A GPU command-streamer error panics unconditionally.** `tglHostCSBFatal` has no switch: one rejected CSB
   intake (`error=4`, `Error::Rejected`) is enough to stop the machine mid-session, with the accelerator interrupt
   context as the stack. Nothing to do with the backlight work; tracked in
   [#3](https://github.com/xqxbf/whateverxe-rpl-hx/issues/3).
10. **Panics hang with `debug=0x100`.** Removed from the reference boot-args; adding it back means a hung panic
    instead of an automatic reboot.
11. **USB port mapping is out of scope.** A missing port-mapped internal device (SD reader etc.) belongs to
    separate USB mapping work, not to these patches.

## Final summary

Everything below is the state as of 2027-01-01, after the brightness work closed. Three things: the fixed points
the conclusion rests on, how the work was sequenced, and what you can actually run.

### Logical anchor points

Each of these was measured, in this order, and each one removed an explanation from the set.

1. **The panel ignores PCH PWM.** Duty 632→974 is written to `0xC8258` and read back identical, `BXT_BLC_PWM_CTL`
   bit31 is set, `PP_CONTROL=0x67`, 349 backlight calls — and no pixel changes. So "the write did not land" is
   dead; the PWM block does not drive this backlight.
2. **The firmware's own brightness byte exists.** The vendor OS's ACPI dump shows `OperationRegion (MB00,
   SystemMemory, 0xFE700B00, 0x100)` with field `MBDF` at offset `0xDF`, written by the DSDT `_BCM`. Physical
   address `0xFE700BDF`.
3. **It is `SystemMemory`, not `EmbeddedControl`.** ACPICA already maps it, so `IOMemoryDescriptor` reaches it
   with no EC kext — decisive on a board where nothing else exposes the EC.
4. **The mapping works and nobody else writes it.** Probe read `0x23`; forcing brightness to 0.95 / 0.50 / 0.15
   left the byte at `35` every time.
5. **Writing it moves the light.** The first write build booted *darker* because the byte had been left at 5% —
   that is causality. Slider moves then followed, `wrote=1 after==level`.
6. **The byte is a duty percentage with a real zero.** The bottom of the slider switched the backlight off, so the
   driver has to impose a floor instead of relying on hardware.
7. **The EC ramps by itself**, so the driver does not smooth anything, and the mapping can be linear.
8. **The OS value is `duty ≈ slider^4`** (20-point sample), so it must be inverted back to slider position before
   it means anything.
9. **Automatic brightness was fighting the slider** (`AppleLMUController`/`SMCLightSensor`, `ACPI0008`): 1.0 was
   pulled to 0.72 within 5 s. Not a driver drift.

Closed dead ends: PCH PWM registers, `UTIL_PIN_CTL 0x48400`, DPCD `0x722`, `SSDT-PNLF` `_BCM`, and evaluating
ACPI inside the brightness hot path (spinlock deadlock at boot). Details in
[`docs/06-native-brightness-ec.md`](docs/06-native-brightness-ec.md).

### Process

Four measured iterations, each answering one question, each reversible:

1. **Probe only** — map and read, publish `WEXMbdfWrite`, no writes. Answers "reachable?" and "already owned?"
2. **Write behind a boot switch** — one write per brightness event. Answers "does the light follow the byte?"
3. **Floor** — `level = floor + (100 - floor) * pct / 100`, gate removed, floor configurable. Answers "is the
   bottom of the slider usable?"
4. **Linear feel** — invert the OS curve, map slider percentage linearly, keep the old path behind `-wexmap=0`.
   Answers "is the travel even?"

Around the code, the install discipline mattered more than the patches: build → self-check the artifact
(`shasum`, expected record names present) → back up the live kext and verify the backup hash → overwrite → verify
the installed hash → reboot only then, with a known-good EFI on a USB stick → read the record and compare against
the prediction *before* touching the slider.

### Reproducible actions

```sh
# apply (order matters; patch2 needs patch1's output, patch3 needs patch2's)
WEX_SRC=/path/to/WhateverXe-0.9.0
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py
python3 patches/apply_hand_patch3_ec_backlight.py

# build and install
cd "$WEX_SRC" && python3 tools/build.py --release
./tools/install-kext.sh "$WEX_SRC/build/WhateverXe.kext"   # from the repo root, backs up the live kext

# verify after boot (10 little-endian uint64: schema hasPtr raw floor pct level before wrote after writes)
ioreg -l -w0 | grep '"WEXMbdfWrite"'
```

Runtime switches, no rebuild needed: `-wexmap=0` (raw duty pass-through), `-wexfloor=N` (raise the minimum, ≤ 90,
default 3), `-wexmbdf=1` (do not write the byte at all — the record still appears, which is the fastest way to
prove on new hardware whether this byte is the channel).

Re-deriving it on another board: prove the PWM path is dead there first, dump ACPI from the vendor OS, find the
region the firmware brightness method writes, probe before writing, re-measure that machine's OS curve, then
enable floor first and linearity second. Full checklist in
[`docs/06-native-brightness-ec.md`](docs/06-native-brightness-ec.md).

## Quick start

```sh
# 1) source
mkdir -p src && git clone --branch 0.9.0 https://github.com/b00t0x/WhateverXe src/WhateverXe-0.9.0
#    then place Lilu.kext and MacKernelSDK inside src/WhateverXe-0.9.0 (see docs/04)

# 2) patches (p1 first; p2 optional and dependent on p1)
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py
python3 patches/apply_hand_patch3_ec_backlight.py

# 3) build
cd src/WhateverXe-0.9.0 && python3 tools/build.py --release && cd ../..

# 4) install (backs up the existing kext first)
sudo tools/install-kext.sh src/WhateverXe-0.9.0/build/WhateverXe.kext
```

`WEX_SRC=/path/to/WhateverXe-0.9.0` overrides the default source location. Requirements, OpenCore preconditions and rollback: [`docs/04-build-and-install.md`](docs/04-build-and-install.md).

## Layout

```
patches/   patch scripts (targeted replacements against 0.9.0 source) + rationale
tools/     probe.py diagnostics, install-kext.sh, backup-esp.sh
config/    sanitized OpenCore reference config, boot-args diff, kext list
machines/  per-machine facts (panel, SMBIOS, boot-args, register readings)
docs/      root cause, patch1, patch2, brightness (investigation + solution), build/install, diagnostics
```

## Credits and license

Upstream: [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe), [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics), [AMFIAnchor](https://github.com/b00t0x/AMFIAnchor). Lineage: [acidanthera/WhateverGreen](https://github.com/acidanthera/WhateverGreen), [acidanthera/Lilu](https://github.com/acidanthera/Lilu), [acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK).

BSD-3-Clause, retaining upstream's copyright notice. Patches, scripts and docs added here are released under the same license. See [LICENSE](LICENSE).
