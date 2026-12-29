# Changelog

Format loosely follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Version numbers here are independent of upstream WhateverXe.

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
