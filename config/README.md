# config/

Reference OpenCore configuration. **Not a drop-in EFI.**

| File | Content | Usable directly? |
|---|---|---|
| `config.plist` | the config this machine runs, sanitized | no — `MLB`/`ROM`/`SystemSerialNumber`/`SystemUUID` are placeholders |
| `bootargs.diff` | record of the 2026-12-28 boot-args change (removing `debug=0x100`) | evidence only |
| `esp-kexts-list.txt` | full `Kexts/` listing at backup time | use it to check what you are missing |

## Required before use

1. **Replace the four placeholders** under `PlatformInfo > Generic`: `MLB`, `ROM`, `SystemSerialNumber`, and `SystemUUID`. Generate values for `MacBookPro16,2` with OpenCore's tooling or GenSMBIOS
2. **Sanity-check boot-args**: these are tuned for FX607JV (see `machines/fx607jv/README.md`); do not copy them to a different model
3. **Check kext order**: `Lilu` before `WhateverXe`, and no `WhateverGreen` alongside
4. **`csr-active-config`** must be `03080000`

Placeholder style (deliberately obvious):

```xml
<key>MLB</key>                <string>REPLACE-ME-MLB</string>
<key>SystemSerialNumber</key> <string>REPLACE-ME-SERIAL</string>
<key>SystemUUID</key>         <string>00000000-0000-0000-0000-000000000000</string>
```

Filling these in matters: iServices login will fail without them, and this config has never been boot-tested in the placeholder state — do not treat it as evidence that it boots.

## About `bootargs.diff`

The diff headers carry the absolute paths from the machine at the time (`/Users/<user>/Desktop/...`, `/Volumes/ESP_disk0s1/...`). They are kept as provenance, not as something to `patch -p1`.

The only real change:

```
- keepsyms=1 debug=0x100 nvfb=1 ...
+ keepsyms=1 nvfb=1 ...
```

Reason: `debug=0x100` makes panics hang on this machine instead of rebooting — only a long power-button press gets you out.

Run `sudo tools/backup-esp.sh` before touching any of this; it leaves you a complete `EFI/OC` you can copy back.
