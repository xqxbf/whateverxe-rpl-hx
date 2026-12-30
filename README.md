# whateverxe-rpl-hx

English | [中文](README_CN.md)

Source-level patches that make the internal eDP panel light up on Raptor Lake-HX laptops running macOS, on top of [WhateverXe](https://github.com/b00t0x/WhateverXe) 0.9.0.

| Platform | OS | State |
|---|---|---|
| i7-13650HX (RPL-HX) + UHD iGPU, eDP panel 2560×1600 | macOS 26.7.5 Tahoe (25G450) | Panel lit, HiDPI correct, Metal active; **brightness not adjustable** |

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

Two variants ship as separate releases:

- **`v0.1.0-lit`** — patch1 only. Panel lit, acceleration active, backlight at panel default.
- **`v0.1.0-smooth`** — patch1 + patch2. Same display state plus the completed PWM write path; still no adjustable brightness.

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

Build and test status:

| Check | Result |
|---|---|
| Clean 0.9.0 + patch1 build | passes, ~1.98 MB kext; differs from the historical build by 17 bytes (LC_UUID + version string) |
| Clean 0.9.0 + patch1 + patch2 build | passes; 328 bytes off the historical build, not chased to byte equality |
| Patch replay | patch1+patch2 output matches the hand-edited tree line for line |
| Upstream `tools/test.py` | baseline (clean 0.9.0) 229 passed / 0 failed; after both patches 227 passed / 2 failed (`adls_panel_pwm`, `display13_panel_runtime`) — exactly the two functions whose semantics changed, documented in [`patches/README.md`](patches/README.md) |
| Real hardware | FX607JV / RPL-HX / Tahoe 26.7.5 — see table above |

## Current bugs and limitations

Ordered by how likely you are to hit them.

1. **Brightness cannot be adjusted.** The chain completes (349 events; duty 632→974 written and read back identically; CTL bit31 set) and the picture never changes — this panel's backlight is not driven by PCH PWM. The remaining channels (eDP AUX DPCD `0x720`, EC/ACPI `_BCM`) are large changes with a real risk of returning to a black screen. See [`docs/03-brightness-not-adjustable.md`](docs/03-brightness-not-adjustable.md)
2. **Two upstream unit tests fail by design.** `adls_panel_pwm` and `display13_panel_runtime` assert the behaviour this project intentionally removes. Not a regression — do not "fix" them by editing the tests.
3. **Rebuilt binaries are not byte-identical to the releases** (patch1+patch2 differs by 328 bytes). Record your own `shasum`; never treat hash equality as verification.
4. **The reference config cannot boot as-is.** `MLB`/`ROM`/`SystemSerialNumber`/`SystemUUID` are placeholders and that state has never been boot-tested.
5. **Single machine validated, and display wake is flaky on this path.** No external display, no Thunderbolt output.
   Doze → wake is a coin flip: **3 of 14 wakes** came back to a black screen, with three different failure
   signatures, all inside `AppleIntelTGLGraphicsFramebuffer`'s wake re-init and none of them retried.
   The patches here do not touch the wake path and upstream already reports the same symptom class
   ([#399](https://github.com/b00t0x/WhateverXe/issues/399), [#343](https://github.com/b00t0x/WhateverXe/issues/343)).
   Logs, statistics and the capture procedure: [#1](https://github.com/xqxbf/whateverxe-rpl-hx/issues/1).
6. **Panics hang with `debug=0x100`.** Removed from the reference boot-args; adding it back means a hung panic instead of an automatic reboot.
7. **USB port mapping is out of scope.** A missing port-mapped internal device (SD reader etc.) belongs to separate USB mapping work, not to these patches.

## Quick start

```sh
# 1) source
mkdir -p src && git clone --branch 0.9.0 https://github.com/b00t0x/WhateverXe src/WhateverXe-0.9.0
#    then place Lilu.kext and MacKernelSDK inside src/WhateverXe-0.9.0 (see docs/04)

# 2) patches (p1 first; p2 optional and dependent on p1)
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py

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
docs/      root cause, patch1, patch2, brightness investigation, build/install, diagnostics
```

## Credits and license

Upstream: [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe), [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics), [AMFIAnchor](https://github.com/b00t0x/AMFIAnchor). Lineage: [acidanthera/WhateverGreen](https://github.com/acidanthera/WhateverGreen), [acidanthera/Lilu](https://github.com/acidanthera/Lilu), [acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK).

BSD-3-Clause, retaining upstream's copyright notice. Patches, scripts and docs added here are released under the same license. See [LICENSE](LICENSE).
