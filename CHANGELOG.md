# Changelog

Format loosely follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Version numbers here are independent of upstream WhateverXe.

## 0.2.0 · 2027-01-01

Native, hardware-level brightness. The slider now moves the panel through the byte the firmware itself uses.

### Added

- `patches/apply_hand_patch3_ec_backlight.py` (patch3): writes byte `0xDF` of ACPI `OperationRegion (MB00,
  SystemMemory, 0xFE700B00, 0x100)` — physical `0xFE700BDF`, the byte the OEM `_BCM` writes — so the EC dims the
  backlight. Imposes a floor (default 3) because the byte's 0 is a real backlight-off, and inverts the measured OS
  curve so every slider step is the same size. Requires patch1 + patch2
- IORegistry record `WEXMbdfWrite`, schema 4 (10 × `uint64`, documented in `docs/05-diagnostics-reference.md`)
- Runtime switches, no rebuild: `-wexmap=0` (raw duty pass-through), `-wexfloor=N` (raise the minimum, ≤ 90),
  `-wexmbdf=1` (read without writing — the fastest way to test the hypothesis on new hardware)
- `docs/06-native-brightness-ec.md`: the nine measured anchor points the conclusion rests on, the closed dead ends,
  the four-step process, and a checklist for re-deriving this on another board
- Registration of the three new boot arguments in `tests/fixtures/boot_argument_names.json`, so upstream's
  `boot_arguments` test keeps passing without touching test logic

### Changed

- `docs/03-brightness-not-adjustable.md` marked **superseded**: its PWM half holds, its "nothing else is
  reachable" conclusion does not
- `README.md` / `README_CN.md`: final summary (anchor points, process, reproducible actions), brightness facts in the
  results table, first three entries of the bug list replaced with what actually happens now
- `machines/fx607jv/README.md`: the EC byte, the floor, and the automatic-brightness behaviour recorded as
  machine facts

### Releases

- `v0.2.0-brightness` — patch1 + patch2 + patch3. Two kexts attached: the clean replay (`e0ce6eae…`, never booted)
  and the build validated on hardware (`6ebd18ae…`)

### Verified

- Clean 0.9.0 + patch1 + patch2 + patch3: applies, builds (`e0ce6eae…`, 1,984,672 B), every replacement matched once
- Upstream `tools/test.py`: 227 passed / 2 failed — the same two by-design failures as patch1+patch2, no new ones
- Hardware, FX607JV / RPL-HX / Tahoe 26.7.5: slider moves the panel, floor of 3 holds ("darkest usable", no black
  out), full brightness matches the vendor OS, record reads `schema=4 … level=55 after=55 wrote=1`

### Known unresolved

- The EC ramps internally, so the picture trails the slider slightly; measured as EC behaviour, not driver latency
  (0.07 ms per write, ~21 ms between writes during a drag)
- Automatic brightness re-enables itself after a reboot and compresses the usable range
- The brightness byte persists across reboots (a shutdown at 5% boots at 5%)
- Still one machine; the clean replay kext has not been booted (the validated binary carries two inert experiments)

## 0.1.0 · 2026-12-30

First release as a project. The previous use of this repository (an EFI state backup) is abandoned.

### Added

- `patches/apply_hand_patch.py` (patch1): converts the hard veto in `adlsCapturePanelPWM` into a non-fatal fallback; the internal panel lights up
- `patches/apply_hand_patch2.py` (patch2): trusts the live PWM period, enables `BXT_BLC_PWM_CTL` before writing duty (requires patch1)
- IORegistry diagnostics: `WEXPanelTimingCall`, `WEXPanelTimingReject`, `WEXPanelPowerSnapshot`, `WEXPanelPWMTargetReject`, `WEXPanelPWMCapture`, `WEXLightUpEDPRecord`, `WEXBacklightRecord`, `WEXPWMWrite`
- `tools/probe.py`: reads and decodes all of the above
- `tools/install-kext.sh`: locates the OpenCore ESP, backs up the existing kext, installs and verifies hashes
- `tools/backup-esp.sh`: full `EFI/OC` snapshot plus kext list and key hashes
- `config/config.plist`: sanitized OpenCore reference config (serial / MLB / ROM / UUID are placeholders)
- Documentation: root cause, patch1, patch2, brightness investigation, build/install, diagnostics

### Releases

- `v0.1.0-lit` — patch1 only (panel lit, acceleration, backlight at default)
- `v0.1.0-smooth` — patch1 + patch2 (same display state, completed PWM write path, brightness still fixed)

### Fixed

- patch2 originally emitted `uint64_t[]{period?1:0,...}`, which fails under C++11 narrowing rules; now `period?uint64_t(1):uint64_t(0)`, so a clean 0.9.0 tree builds directly
- The reference config's `boot-args` no longer carries `debug=0x100` (verified to hang panics on this machine)

### Verified

- Clean 0.9.0 + patch1 → `tools/build.py --release` passes; binary differs from the historical build by LC_UUID only (17 bytes)
- Clean 0.9.0 + patch1 + patch2 → builds; ~1.98 MB
- Real hardware, ASUS TUF F16 (FX607JV) / RPL-HX / macOS 26.7.5 Tahoe: internal panel 2560×1600 lit, Metal active
- Upstream `tools/test.py`: baseline 229 passed / 0 failed; after both patches 227 passed / 2 failed (`adls_panel_pwm`, `display13_panel_runtime` — the two changed semantics; see `patches/README.md`)

### Known unresolved

- Brightness is not adjustable; every driver-side hypothesis was ruled out, and the panel does not use PCH PWM (`docs/03-brightness-not-adjustable.md`)
- Validated on one machine only; other RPL-HX hardware is theoretical
- The patch1+patch2 rebuild is 328 bytes off the historical build, not chased to byte equality
