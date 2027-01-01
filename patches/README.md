# patches/

Three scripts. Both are **source-level semantic patches**, not binary byte swaps: Python performs targeted text replacements in `kern_xe.cpp` / `kern_xe.hpp`, validating uniqueness before and after each edit.

## Order and dependency

```
apply_hand_patch.py                   patch1  panel light-up        (required)
        ↓
apply_hand_patch2.py                  patch2  live period + CTL     (optional, depends on patch1's output)
        ↓
apply_hand_patch3_ec_backlight.py     patch3  EC brightness channel (depends on patch2's output)
```

each patch's search strings are code produced by the previous one, so **applying patch2 alone, or patch3 without
patch2, always ends in MISMATCH**.

patch3 also inserts the three new boot arguments into `tests/fixtures/boot_argument_names.json`, because upstream's
`boot_arguments` test asserts that every `PE_parse_boot_argn` name lives in the `-wex` namespace and is registered
there. Registering them is the sanctioned way; special-casing the test is not.

## Why text replacement instead of a diff

The guarded functions in 0.9.0 have extremely long single-line conditions, which makes `git apply` context fragile; what the patch expresses is precisely "split these guards apart". Targeted replacement via `rep(old, new, tag)` gives:

- no match, or multiple matches → `MISMATCH <tag> count=N` and a non-zero exit, so a half-patched tree cannot happen
- the patch reads as itself: `old` is the verbatim upstream, `new` is the verbatim result
- upstream bumps break loudly instead of silently patching the wrong spot

## Environment

| Variable | Default | Meaning |
|---|---|---|
| `WEX_SRC` | `<repo>/src/WhateverXe-0.9.0` | source root (must contain `WhateverXe/kern_xe.cpp`) |

```sh
WEX_SRC=~/work/WhateverXe-0.9.0 python3 patches/apply_hand_patch.py
```

## Before patching

- source must be **0.9.0** and clean (`git status` empty)
- to test both patches, start from a clean tree and apply in order; re-running requires `git checkout -- WhateverXe/` first

## After patching

```sh
cd "$WEX_SRC" && python3 tools/build.py --release
```

Output `build/WhateverXe.kext`. Known build trap: patch2's `uint64_t[]{period?1:0, ...}` fails with `non-constant-expression cannot be narrowed from type 'int' to 'uint64_t'` under C++11. This repo's script already emits `period?uint64_t(1):uint64_t(0)` — do not revert that.

## Rollback

```sh
cd "$WEX_SRC" && git checkout -- WhateverXe/kern_xe.cpp WhateverXe/kern_xe.hpp
```

## Adding your own change

Follow the existing shape:

```python
old = """...verbatim upstream..."""
new = """...what you want..."""
rep(old, new, "your-tag")
```

`rep()` guarantees a single match before touching anything. **Never** add fuzzy or best-effort matching here — this patch edits a kernel driver's panel power path, and a wrong match means a black screen.

## Upstream unit tests go red on purpose

Upstream ships CPU-side unit tests (`python3 tools/test.py`) that assert **upstream semantics**: a failed PWM capture must veto light-up, and `display13` panel runtime must be refused. This project changes exactly those two behaviours, so:

- **baseline (clean 0.9.0)**: 229 passed, 0 failed
- **after patch1 + patch2**: 227 passed, 2 failed — `adls_panel_pwm` and `display13_panel_runtime`, the two functions in question
- **after patch1 + patch2 + patch3**: still 227 passed, 2 failed — patch3 changes no function those tests cover, and its
  boot arguments are registered, so `boot_arguments` stays green

Those two failures are neither an environment problem nor a missing edit; they are the necessary consequence of changing the semantics. If you upstream this work, add tests covering the degraded behaviour — do not rewrite the existing assertions.
