# 04 · Build and install

## Prerequisites

| Item | Requirement | Notes |
|---|---|---|
| macOS | 26.7 or newer (Tahoe) | upstream requirement for Tahoe; older systems are untested by this project |
| Xcode Command Line Tools | any version with `xcrun clang++` | upstream `tools/build.py` calls `xcrun clang++` directly, no full Xcode needed |
| Python | 3.8+ | for the patch scripts and the upstream builder |
| WhateverXe source | **tag 0.9.0** | the patch search strings are written against 0.9.0; other versions abort with MISMATCH |
| Lilu.kext | ≥ 1.7.2 | must be placed inside the source tree (`src/WhateverXe-0.9.0/Lilu.kext`) |
| MacKernelSDK | required by upstream | same, inside the source tree |

## Get the source

```sh
mkdir -p src
git clone --branch 0.9.0 https://github.com/b00t0x/WhateverXe src/WhateverXe-0.9.0
```

`Lilu.kext` and `MacKernelSDK` are gitignored local dependencies upstream; supply them yourself:

```sh
# MacKernelSDK: from acidanthera's MacKernelSDK release, the MacKernelSDK/ folder (Headers, Library)
cp -R /path/to/MacKernelSDK        src/WhateverXe-0.9.0/

# Lilu.kext: acidanthera/Lilu release kext (its Contents/Resources/Library/plugin_start.cpp is what the build needs)
cp -R /path/to/Lilu.kext           src/WhateverXe-0.9.0/
```

Sanity check the layout:

```sh
ls src/WhateverXe-0.9.0/MacKernelSDK/Headers          # should contain IOKit/ etc.
ls src/WhateverXe-0.9.0/Lilu.kext/Contents/Resources/Library/plugin_start.cpp
```

## Apply the patches

```sh
python3 patches/apply_hand_patch.py      # patch1, required
python3 patches/apply_hand_patch2.py     # patch2, optional (needs patch1)
```

Both scripts validate uniqueness of every replacement: `count != 1` prints `MISMATCH <tag> count=N` and exits non-zero, so a half-patched tree is impossible. Consequences:

- reset the tree (`git checkout -- .`) before re-running a patch
- `MISMATCH capture count=0` on patch2 usually means patch1 was skipped or applied in the wrong order

Source elsewhere:

```sh
WEX_SRC=/abs/path/WhateverXe-0.9.0 python3 patches/apply_hand_patch.py
```

## Build

```sh
cd src/WhateverXe-0.9.0
python3 tools/build.py --release
```

Output: `build/WhateverXe.kext` (~1.98 MB, x86_64 kext bundle).

The build prints several hundred warnings (`-Wshorten-64-to-32` and friends; upstream code generates them anyway). **Only `error:` matters.** Known trap: patch2's `uint64_t[]{period?1:0,...}` trips `non-constant-expression cannot be narrowed` under C++11 — this repo's script already emits `period?uint64_t(1):uint64_t(0)`.

## OpenCore preconditions

These come from upstream, not from this project, but missing one means a black screen or a kext that never loads:

1. **Kext order**: `Lilu` before `WhateverXe`
2. **AMFIAnchor** + `AMFIAnchorInjector.kext`, installed per upstream docs
3. **`csr-active-config = 03080000`** (`0x803`)
4. **boot-args** at minimum:

   ```text
   -allow3d -disablegfxfirmware
   ```

   The reference config in `config/config.plist` is what this machine actually runs. Notes on its choices:

   - `-igfxdvmt`: needed when DVMT is fixed at 60 MB, together with `framebuffer-stolenmem=0000C003`; unnecessary at 96 MB
   - `keepsyms=1`: keeps symbols so panics are readable
   - **do not add `debug=0x100`**: on this machine it makes panics hang instead of rebooting, leaving only a long power-button press

5. **Never enable WhateverGreen at the same time** (both hook the same paths)
6. Set DVMT to **96 MB** in BIOS where possible

## Install / roll back

```sh
# install (backs up the existing WhateverXe.kext to ~/Desktop/whateverxe-bak-<timestamp>/)
sudo tools/install-kext.sh src/WhateverXe-0.9.0/build/WhateverXe.kext

# full ESP snapshot — run this before changing anything
sudo tools/backup-esp.sh

# read-only check of what is currently installed
shasum -a 256 /Volumes/EFI/EFI/OC/Kexts/WhateverXe.kext/Contents/MacOS/WhateverXe
```

Rollback: copy the `.bak-<timestamp>` directory back over `Kexts/WhateverXe.kext`. Always restore on the same ESP — never move a config between machines.

## Verify it actually took effect

```sh
python3 tools/probe.py
```

Expected when the panel is lit:

| Property | Expected |
|---|---|
| `WEXLightUpEDPRecord` | first field 1, `wanted=1` |
| `WEXPanelPowerSnapshot` (tag=2) | `PP_STATUS=0x80000008`, `PP_CONTROL=0x67` |
| `WEXPanelTimingReject` / `WEXPanelPWMTargetReject` | with patch2, mostly not refreshed (or explainable bits) |

Reading a black screen: check `WEXPanelTimingCall` first — empty means the callback was never invoked (look upstream: SMBIOS, DVMT). Has a value but black? Take `WEXPanelTimingReject`'s bit and match it against the table in `01-patch1-non-fatal-fallback.md`.

## Build reproducibility

Same source plus the same Xcode CLT gives a stable code section. Measured: clean 0.9.0 + patch1 rebuilt to a binary that differs from the historical published one by **17 bytes only** (16-byte LC_UUID + 1 version byte), identical size.

patch1+patch2, however, came out **328 bytes different** from the historical build and was not chased down to byte equality (differences live in debug info). Therefore:

- never use "hash matches" as the acceptance criterion; use **code-section behaviour**
- record your own `shasum` before installing your own build
- different Xcode versions are not guaranteed to match
