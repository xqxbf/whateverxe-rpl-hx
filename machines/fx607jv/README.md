# ASUS TUF Gaming F16 (FX607JV) — machine record

Only **machine-specific** facts live here. The patches themselves follow the RPL-HX platform, not the model, but every value below is void on another machine.

## Hardware

| Item | Value |
|---|---|
| Model | ASUS TUF Gaming F16 (FX607JV) |
| CPU | Intel Core i7-13650HX (Raptor Lake-HX) |
| iGPU | Intel UHD Graphics (RPL-HX integrated, drives the internal panel) |
| dGPU | NVIDIA RTX 4060 Laptop (Ada AD107, **not involved in display**) |
| Panel | MNG007DA5-1 / CSOT T3, eDP, 2560×1600 |
| RAM | 16 GB |
| Storage | disk0 = macOS (APFS, ESP = `disk0s1`); disk1 = Windows (NTFS + 32G RESTORE) |

## Software

| Item | Value |
|---|---|
| OS | macOS 26.7.5 Tahoe (build 25G450) |
| Bootloader | OpenCore (`EFI/OC`, from the sanitized `config/config.plist`) |
| SMBIOS | spoofed `MacBookPro16,2` |
| Driver stack | Lilu → WhateverXe (patched) → AMFIAnchor + injector |
| `csr-active-config` | `03080000` (`0x803`) |

## boot-args (what this machine runs)

```text
keepsyms=1 nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth nvrmacpibl=1 -vi2c-force-polling -allow3d -disablegfxfirmware -igfxdvmt
```

| Flag | Why it is here |
|---|---|
| `keepsyms=1` | keeps symbols so panics are readable |
| `nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth nvrmacpibl=1` | dGPU-side (NVMTL translation layer) leftovers; the dGPU does not drive displays but the machine was configured with these |
| `-vi2c-force-polling` | VoodooI2C touchpad; this board's I2C needs polling |
| `-allow3d -disablegfxfirmware` | upstream requirements — missing either means the driver won't claim the iGPU |
| `-igfxdvmt` | DVMT is fixed at 60 MB here; pairs with `framebuffer-stolenmem=0000C003` |

**Do not add `debug=0x100`**: on this machine a panic then hangs instead of rebooting; only a long power-button press recovers.

## Panel register readings (healthy state)

| Register | Value | Meaning |
|---|---|---|
| `PP_STATUS` (`0xC7200`) | `0x80000008` | panel power sequencing complete |
| `PP_CONTROL` (`0xC7204`) | `0x67` | power on + backlight enable |
| `PWM FREQ` (`0xC8254`) | 17777 (patch1) / 19200 (patch2) | ~1000 Hz, written by the donor |
| `PWM DUTY` (`0xC8258`) | follows brightness 632→974 | written and read back identically |
| `PWM CTL` (`0xC8250`) | `0` (patch1) / `0x80000000` (patch2) | master enable |
| `fuse` (`0x42000`) | `0x8C000000` | bit24 = 0, upstream gate permanently false |
| ACPI `MB00` byte (`0xFE700BDF`) | 3..100, follows the slider | the backlight channel that works (patch3) |

## Machine-specific traps

- **Panics do not auto-reboot with `debug=0x100`** — they hang
- **System Settings takes 1–3 s to open a pane** after clicking the sidebar (faster the second time); system-level, not addressed here
- **S3 sleep is unavailable** — accepted, not being attempted
- **Thunderbolt is not driven**; the non-Thunderbolt USB-C port works
- **Brightness is adjustable natively** through ACPI `OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100)` byte
  `0xDF`. That region is `SystemMemory`, so no EC driver is needed. Floor is 3 (0 is a real backlight-off); the
  user's "darkest usable" position measured as slider 0.371 / OS value 2580. See `../../docs/06-native-brightness-ec.md`
- **Automatic brightness re-enables itself after every reboot** (`DisplayBrightnessAuto=1`) and holds the slider
  below full; disabling it is required for the top of the range
- **The brightness byte survives shutdown**, so the next boot starts at the previous level until the slider moves
- The ESP is FAT32 and `diskutil unmount` often hangs (no process holding it); remount or reboot

## Out of scope here

- **USB port mapping** (Tahoe port-table field renames, the per-controller 15-port limit) is a separate line of work, unrelated to these iGPU patches
- Windows boot order, Minecraft performance, audio layout — also not here
