# 02 · patch2: trust the live period, enable the PWM control register

File: `patches/apply_hand_patch2.py` · Target: WhateverXe 0.9.0 · Requires: **patch1 must be applied first** (patch2's search strings are the code patch1 produced)

patch1 gets the panel lit, but the backlight sits at the panel's default level. This layer asks a narrower question: the PWM values are clearly being written, so why does nothing change?

## Why the fuse gate cannot stay

`adlsCapturePanelPWM` only calls `PanelPWM::select(...)` when fuse bit24 is set. On RPL-HX that bit is permanently 0, which means **upstream's acceptance path never executes at all**, regardless of whether the panel is actually configured.

Meanwhile the hardware looks fine: the donor already programmed `FREQ(0xC8254) = 19200` and a `DUTY(0xC8258)` that follows the slider. The silicon can do it; the gate refuses to open.

p2-1 flips the order — check the live period first:

```cpp
const auto period = read(0xC8254), control = read(0xC8250);
const bool fuseGate = wells != ~0U && fuse != ~0U && (wells & 1) && (fuse & 0x01000000);
if (period && period != ~0U)
    s->adlsPanelPWM = XELP::PanelPWM::select(period, control, 0, p.pwmHz, p.activeLowPWM);
else if (fuseGate)
    s->adlsPanelPWM = XELP::PanelPWM::select(period, control, read(0xC2014), p.pwmHz, p.activeLowPWM);
```

Live period wins; fuse is only a fallback. `WEXPanelPWMCapture[0]` becomes "is period valid" instead of reporting the fuse verdict as if it were the outcome.

## Why the control register needs its own write

`BXT_BLC_PWM_CTL` (`0xC8250`) bit31 is the PWM master enable. On this machine the donor writes FREQ/DUTY but leaves CTL at `0` (patch1 era), so duty changes have no effect.

p2-2 enables it right before writing duty, and **only when it is not already set**, so brightness events don't keep overwriting hardware state:

```cpp
const auto ctl = read(0xC8250);
uint32_t enabled = 0;
if (!(ctl & 0x80000000U)) {
    wrapTGLRegisterWrite(access, 0xC8250, 0x80000000U | s->adlsPanelPWM.polarity);
    enabled = 1;
}
wrapTGLRegisterWrite(access, 0xC8258, duty);
```

Observation is upgraded to two levels:

- `WEXBacklightRecord = {call#, captured, targeted, computed, brightness, duty, period, polarity}` — the call number uses `__sync_add_and_fetch`, so you can see how many times the system actually asked
- `WEXPWMWrite = {call#, brightness, duty, period, polarity, CTL before, enabled?, DUTY read back}` — the read-back is the important field: unchanged read-back means the write never landed; changed read-back with unchanged picture means the panel does not use PCH PWM

## Result: the chain works, the panel does not respond

On the machine:

```
WEXBacklightRecord = [349, 1, 1, 1, 3327, 974, 19200, 0]
WEXPWMWrite        = [349, 3327, 974, 19200, 0, 0x80000000, 0, 974]
TGLBacklightPWM    = [1, 350, 974, CTL=0x80000000, FREQ=19200, 974]
```

Reading it:

- brightness events reached the driver **349 times**
- capture / target / compute all succeeded
- duty tracked the slider from 632 up to 974
- CTL bit31 set, FREQ stable at 1000 Hz
- **DUTY read back 974, identical to the written value** — the write is accepted at hardware level
- the picture never changes

Conclusion: **this panel's backlight is not controlled by PCH PWM.** patch2's real value is eliminating "the driver didn't write it correctly" as a hypothesis and pointing at the actual backlight channel. See `03-brightness-not-adjustable.md`.

## An honest note

patch2 is the "smooth" variant, and it **did not fix brightness**. What it does:

1. removes the dead fuse heuristic from the critical path
2. completes the PWM write path and leaves read-back evidence
3. the subjective note from that day was "smoother than the discrete-GPU era", but that is a feeling, not a measurement — no frame-rate or latency numbers were captured, so don't quote it as performance data
