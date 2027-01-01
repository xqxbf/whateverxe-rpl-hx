# 03 · Brightness is not adjustable: investigation result

> **Superseded (2026-01-01).** This document is the state of the investigation *before* the ACPI dump. The
> conclusion below — "the panel ignores PCH PWM, nothing else is reachable, stop" — was correct about the PWM
> half and premature about the rest: the firmware's brightness byte was found afterwards and the channel now
> works. Read it as the record of what was ruled out; the solution and its measurements are in
> [`06-native-brightness-ec.md`](06-native-brightness-ec.md).

## Bottom line

**This machine's (FX607JV) internal panel backlight is not driven by PCH PWM.** Everything the driver can do has been done: brightness events arrive, duty is computed, the register write lands, the read-back matches — and the panel does not react. The remaining plausible channels are either large changes or risk putting a working display back to black, so the investigation stops here.

## Ruled out

### 1. Brightness keys / slider never reach the driver — ruled out

`WEXBacklightRecord`'s call counter climbs to 349; `AppleBacklightDisplay` calls the driver on every brightness change.

### 2. Wrong object in the chain — ruled out

`AppleBacklightDisplay` sits under `IGPU@2/AppleIntelFramebuffer@0/display0`, not under ACPI `PNLF`. It is the standard framebuffer → PCH PWM path, not a mis-routed branch.

### 3. Duty computed wrong — ruled out

`brightness 3327 → duty 974`, consistent with `period 19200`; duty moves monotonically from 632 to 974 as the slider rises.

### 4. Write does not land — ruled out

`WEXPWMWrite`'s "DUTY read back" equals 974, the value written. Hardware accepts the write.

### 5. Enable bit missing — ruled out

patch2 writes the `0x80000000` enable; afterwards `CTL = 0x80000000`, `FREQ = 19200`, stable, picture unchanged.

## What is left: the panel ignores PCH PWM

PCH backlight PWM is designed for machines where the PCH drives panel backlight directly. Some machines instead use:

| Channel | How it works | What it would take |
|---|---|---|
| **eDP AUX / DPCD 0x720** | VESA display control registers written over AUX transactions; the panel's own backlight controller dims | driver-side AUX transactions racing the framebuffer lifecycle — large change |
| **EC / ACPI `_BCM`** | embedded controller dims, macOS goes through an ACPI method | correct PNLF plus ASUS EC method mapping, highly machine-specific |
| **PCH PWM (tried)** | write `0xC8250/0xC8254/0xC8258` | verified: written, no reaction |

ASUS laptops usually use the EC route. Important caveat: **this machine has no asus_ec driver under macOS** (the same precondition confirmed during the USB work), so EC is not "just write an SSDT".

## Why it stops here

- The only payoff is adjustable brightness; the cost is touching display/framebuffer init, with a real risk of turning the current working configuration black
- There is no external display as a fallback on this machine; a black screen means blind recovery from a prior EFI backup — which is why `tools/backup-esp.sh` exists
- Decision at the time: pause, lock in the working state first

## If someone wants to continue

Suggested order:

1. **Get AUX evidence first**: without changing code, check whether `AppleIntelFramebuffer` issues any DPCD `0x720` write during init (a read-only hook on AUX requests is enough)
2. **Then evaluate EC**: confirm whether `_BCM` exists in ACPI and find the EC dimming register offsets; ASUS EC methods usually live under `\_SB.PCI0.LPCB.EC0`
3. **Only then change code**: with evidence from both steps, and a full EFI backup before touching anything

If any of those pieces is missing, don't move — the risk/reward on this path does not justify it.
