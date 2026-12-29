# 00 · Root cause: why the internal panel stays black

## Symptom

WhateverXe loads, the iGPU is claimed and shows up in IORegistry, but the internal panel stays completely black with no backlight. An external display shows a running system. Unload WhateverXe and the panel *does* light up (just without acceleration) — so the native light-up path works and the driver is the one blocking it.

## Where the gate is

In upstream `kern_xe.cpp`, `adlsCapturePanelPWM` starts with:

```cpp
const auto wells = read(0x45404), fuse = read(0x42000);
if (wells != ~0U && fuse != ~0U && (wells & 1) && (fuse & 0x01000000)) {
    // trust period/control, build adlsPanelPWM
}
```

And its caller `wrapADLSLightUpEDP` treats the result as a hard condition:

```cpp
if (s->adlsDisplaySelected && s->adlsWiring.panel) {
    if (!adlsCapturePanelPWM(controller)) return kIOReturnNotReady;   // ← veto
    *reinterpret_cast<uint32_t *>(static_cast<uint8_t *>(controller) + 0xE60) = s->adlsPanelPWM.period;
}
const auto result = FunctionCast(wrapADLSLightUpEDP, s->orgADLSLightUpEDP)(controller, fb, path, timing);
```

Once `kIOReturnNotReady` comes back, the native `LightUpEDP` sequence never runs — and that sequence is exactly what powers the panel (PPS0/PPS1/PPS2/PPS3). **So "can't capture PWM" is wired to "don't power the panel".** That coupling is the bug.

## Why it always fails on RPL-HX

Measured registers:

| Register | Value | Meaning |
|---|---|---|
| `0x42000` (fuse) | `0x8C000000` | bit24 (`0x01000000`) = **0** |
| `0x45404` (wells) | not recorded per-bit | feeds the `wells & 1` "channel ready" check |

`0x8C000000` in binary starts `1000 1100 …` — bit24 is clear. Upstream uses that fuse bit as a silicon-level "this chip has PCH PWM backlight" capability flag. On RPL-HX it is never set (or no longer means that), so the condition is permanently false, execution never reaches `PanelPWM::select`, the function returns `valid() == false`, and the light-up sequence is vetoed.

In other words: **not a misconfiguration — an upstream assumption about this silicon that does not hold.** Upstream's own README lists RPL-S/HX internal panel under "expected to work, not yet tested on hardware", which matches this gap exactly.

> Note on evidence: the `0x42000` reading is a direct register read taken during bring-up. The `WEXPanelTimingReject` / `WEXPanelPWMTargetReject` bit masks were added *by this patch set*, so "rejected at the fuse gate" is an inference from the register value plus the code path, not a first-hand log from before the patches.

## Why observe instead of guess

Before changing behaviour, both long guard chains were split into individually observable gates: every `return` in `tglApplyPanelTiming` and `adlsPanelPWMTarget` now records which condition fired into `WEXPanelTimingReject` / `WEXPanelPWMTargetReject`. Next time something goes black, you read a bit instead of bisecting configs.

All diagnostics are published on the IORegistry root node as `Data` (arrays of little-endian `uint64`). See `05-diagnostics-reference.md`.

## Conclusion

Decoupling "PWM capture succeeded" from "the panel may be powered on" is the only low-risk way to get this panel lit — that is the whole of patch1. Making the backlight actually controllable is a separate problem, see `03-brightness-not-adjustable.md`.
