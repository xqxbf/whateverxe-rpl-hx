# 01 · patch1: turn the hard veto into a non-fatal fallback

File: `patches/apply_hand_patch.py` · Target: WhateverXe 0.9.0 · Requires: nothing (first patch)

Six edits in total. Four add observation, two change behaviour. Everything happens inside `WhateverXe/kern_xe.cpp`, plus one declaration added to `kern_xe.hpp`.

## p1-1 `tglApplyPanelTiming`: one `return` becomes 24 bits

Upstream guards this function with a single giant `if (!a || !b || c[0x918] || ...) return;`. When the screen is black you only learn "it didn't get in", not which check refused.

patch1 turns it into a sequence of individual checks; the first failing one records its bit:

```cpp
WEXPanelTimingReject = { bit, controller pointer }
```

Bit table (also in the source comment):

| Bit | Condition | Bit | Condition |
|---|---|---|---|
| 1 | `tglPanelTimingReady` | 4096 | `port` is null |
| 2 | `tglActive` | 8192 | `port[0x117]` |
| 4 | adapter is TGL or adls selected | 16384 | `port+0x548 != cfg` |
| 8 | `nativePPS0` | 32768 | `cfg[0..3]` mismatch |
| 16 | `tglTCNativeFunctions` complete | 65536 | `port+0x550 != 1` |
| 32 | `controller` is null | 131072 | `boundPanel` failed |
| 64 | not the observed controller | 262144 | `access` is null |
| 128 | `controllerSlot` mismatch | 524288 | `power` is null |
| 256 | `orgTGLRegisterRead` null | 1048576 | power owner/state mismatch |
| 512 | `c[0x918]` non-zero | 2097152 | access owner mismatch |
| 1024 | `c+0xD0` non-null | 4194304 | `access+0x50` null |
| 2048 | `c+0xD40 != tglPlatformCopy` | 8388608 | `access+0x60 < 0xC7210` |

Every entry also publishes `WEXPanelTimingCall = {controller, observed controller, apply, 0}`, which answers "was this callback even called".

Behaviour is identical: whatever was rejected is still rejected, now with evidence.

## p1-2 new `tglPanelPowerSnapshot`: read-only sampling

Samples panel registers before and after the light-up sequence. **Read-only**, and it brackets reads with upstream's own `getPG/putPG` power gate:

| Order | Register | Meaning |
|---|---|---|
| 1 | `0xC7200` | PP_STATUS |
| 2 | `0xC7204` | PP_CONTROL |
| 3–4 | `0xC7208` / `0xC720C` | PP divider / aux |
| 5–7 | `0xC8250` / `0xC8254` / `0xC8258` | PWM CTL / FREQ / DUTY |
| 8 | `0xC2014` | alternate period source |
| 9 | `0x45404` | wells |
| 10 | `0x42000` | fuse |

Published as `WEXPanelPowerSnapshot = {tag, the 10 values above}`, `tag=1` before light-up, `tag=2` after. The pair tells you whether PPS ran at all and whether the backlight enable bit was ever set.

## p1-3 `adlsPanelPWMTarget`: same treatment

16 bits, failing one writes `WEXPanelPWMTargetReject = {bit, controller}`. This is the separate gate for "may we write backlight", not the same set of conditions as p1-1 — do not read them interchangeably.

## p1-4 `adlsCapturePanelPWM`: expose the raw registers

Always published, success or not:

```cpp
WEXPanelPWMCapture = { ok, wells, fuse, period, control,
                       period ? 0 : 0xFFFFFFFF,   // alternate period slot
                       panel.pwmHz, panel.activeLowPWM,
                       selected.period, selected.polarity, selected.valid }
```

`fuse` is where `0x8C000000` shows up — the most direct evidence for "stuck at the fuse gate".

## p1-5 **behaviour change**: `wrapADLSLightUpEDP` no longer vetoes

Before:

```cpp
if (s->adlsDisplaySelected && s->adlsWiring.panel) {
    if (!adlsCapturePanelPWM(controller)) return kIOReturnNotReady;   // ← panel never powers
    ...
}
```

After:

```cpp
const bool wanted = s->adlsDisplaySelected && s->adlsWiring.panel;
bool captured = false;
if (wanted) {
    captured = adlsCapturePanelPWM(controller);
    if (captured) *(...)(controller + 0xE60) = s->adlsPanelPWM.period;   // only if captured
}
tglPanelPowerSnapshot(controller, 1);                                    // before
const auto result = FunctionCast(wrapADLSLightUpEDP, s->orgADLSLightUpEDP)(controller, fb, path, timing);
tglPanelPowerSnapshot(controller, 2);                                    // after
WEXLightUpEDPRecord = {1, wanted, captured, result};
return result;
```

The point: **failing to capture PWM now only costs one period write, it no longer blocks the native sequence.** That sequence does not need WEX to power this panel — with WEX unloaded the panel lights up (verified on this machine) — so letting it run is safe.

## p1-6 **behaviour change**: `wrapADLSPanelBacklight` degrades to native

Previously a failed duty computation returned `kIOReturnNotReady`, which silenced the whole backlight interface. Now:

```cpp
if (!computed) return FunctionCast(wrapADLSPanelBacklight, s->orgADLSPanelBacklight)(controller, brightness);
```

`WEXBacklightRecord = {captured, targeted, computed, brightness, duty, period, polarity}` shows where the brightness event stopped.

## Result after patch1

- Panel lit: `PP_STATUS 0x80000008`, `PP_CONTROL 0x67` (PPS complete + backlight enabled)
- Metal works: `MTLCreateSystemDefaultDevice()` returns a real device
- Brightness still fixed: `PWM CTL(0xC8250) = 0`, output never enabled — that is patch2's layer

## Rollback

`git -C src/WhateverXe-0.9.0 checkout -- WhateverXe/kern_xe.cpp WhateverXe/kern_xe.hpp`, then rebuild. To restore the ESP, use the `.bak-<timestamp>` left by `tools/install-kext.sh`.
