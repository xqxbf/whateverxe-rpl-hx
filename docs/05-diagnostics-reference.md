# 05 · Diagnostics reference

The patches publish driver state into the IORegistry **root node** as `Data` holding little-endian `uint64` arrays. No logging flags, no `debug=...` — just read them after boot.

```sh
python3 tools/probe.py          # decodes everything into readable arrays
```

`probe.py` walks the whole `ioreg -a -l -n IGPU` subtree and prints both these properties and the baseline ones the driver already published.

## Property list

| Property | Fields | Written when | Purpose |
|---|---|---|---|
| `WEXPanelTimingCall` | 4 | every `tglApplyPanelTiming` entry | was the callback called at all |
| `WEXPanelTimingReject` | 2 | each gate rejection | which gate blocked timing injection |
| `WEXPanelPowerSnapshot` | 11 | before (tag=1) / after (tag=2) light-up | did PPS run, was backlight enabled |
| `WEXPanelPWMTargetReject` | 2 | each failed backlight write | which gate blocked PWM targeting |
| `WEXPanelPWMCapture` | 10 / 11 | every PWM capture | raw wells / fuse / period / control |
| `WEXLightUpEDPRecord` | 4 | every `LightUpEDP` | degraded execution? did it return success |
| `WEXBacklightRecord` | 7 / 8 | every brightness event | where the brightness chain stopped |
| `WEXPWMWrite` | 8 | patch2, successful write path only | CTL / DUTY before and after |

Field counts differ (7/8, 10/11) because patch2 adds a call counter and drops patch1's alternate-period slot.

## Field layouts

### `WEXPanelTimingCall`

```
[0] controller pointer       [1] observed controller pointer
[2] apply argument (0/1)     [3] reserved, always 0
```

Different pointers mean this callback is not for the controller currently observed; most gates below will reject.

### `WEXPanelTimingReject`

```
[0] matched gate bit         [1] controller pointer at that moment
```

Bit table in `01-patch1-non-fatal-fallback.md`. This property is **overwritten** — it only reflects the latest hit, so read it right after boot before later calls refresh it.

### `WEXPanelPowerSnapshot`

```
[0]  tag (1 = before light-up, 2 = after)
[1]  PP_STATUS     0xC7200
[2]  PP_CONTROL    0xC7204
[3]  0xC7208       PP divider
[4]  0xC720C       PP aux
[5]  PWM CTL       0xC8250
[6]  PWM FREQ      0xC8254
[7]  PWM DUTY      0xC8258
[8]  0xC2014       alternate period source
[9]  wells         0x45404
[10] fuse          0x42000
```

Reading it: `PP_STATUS` low nibble `0x8` means panel power sequencing complete; `PP_CONTROL` `0x67` is the healthy value on this machine. Comparing before/after shows exactly which bits the light-up sequence touched.

### `WEXPanelPWMCapture`

patch1 (11 fields):

```
[0] ok             [1] wells         [2] fuse
[3] period 0xC8254 [4] control 0xC8250
[5] alternate period (0xC2014 when period is 0, else 0xFFFFFFFF)
[6] panel.pwmHz    [7] panel.activeLowPWM
[8] selected period  [9] polarity  [10] valid
```

patch2 (10 fields): drops `[5]`, `[0]` becomes "is period valid", the rest shift left by one.

`[2]` reading `0x8C000000` is the exact bit24=0 situation this project exists for.

### `WEXPanelPWMTargetReject`

```
[0] matched bit     [1] controller pointer
```

Bits 1 → 8388608 follow the `reject()` call order in source: adls not selected, adapter not ADLS, `adlsPanelPWMReady` false, `tglActive` false, controller null, not the observed controller, TC functions incomplete, slot mismatch, `nativePPS0` false, `c[0x918]`, `c+0xD0`, `c+0xD40`, read fn null, write fn null, port null, `port[0x117]`, `port+0x550 > 1`, `boundPanel` false, access null, power null, power owner, access owner, `access+0x50` null, `access+0x60 < 0xC825C`.

### `WEXLightUpEDPRecord`

```
[0] always 1 (record valid)   [1] wanted (ADLS panel selected)
[2] captured (PWM capture ok) [3] return value of the native sequence
```

`wanted=1, captured=0, result=0` is the typical "degraded but lit" combination — exactly what patch1 aims for.

### `WEXBacklightRecord`

patch1 (7 fields):

```
[0] captured   [1] targeted   [2] computed   [3] brightness (raw)
[4] duty       [5] period     [6] polarity
```

patch2 (8 fields): prepends `[0] call number`, the rest shift right.

`brightness` is the system's 0–65535 normalized value; `duty` is the converted register value.

### `WEXPWMWrite` (patch2)

```
[0] call number       [1] brightness      [2] duty written
[3] period            [4] polarity        [5] CTL before write
[6] enable bit added? [7] DUTY read back
```

`[7]` is the valuable one: **read-back equals written value means the hardware accepted the write**. If the picture still does not change, "this panel ignores PCH PWM" is the only explanation left.

## Reading raw bytes without probe.py

```sh
ioreg -a -l -n IGPU | plutil -convert xml1 -o - - | grep -A3 WEX
```

Or in Python:

```python
import subprocess, plistlib, struct
raw = subprocess.run(["ioreg", "-a", "-l", "-n", "IGPU"], capture_output=True).stdout
pl = plistlib.loads(raw)
def walk(n):
    yield n
    for c in n.get("IORegistryEntryChildren", []) or []:
        yield from walk(c)
for n in walk(pl):
    for k, v in n.items():
        if isinstance(k, str) and k.startswith("WEX") and isinstance(v, bytes):
            print(k, struct.unpack("<%dQ" % (len(v) // 8), v))
```

## Performance cost

None worth measuring. Each property is written once per event and holds at most 11 `uint64`s; there is no polling or timer. The only resident cost is the static counter inside `WEXBacklightRecord` (one `uint32`).

## `WEXMbdfWrite` (patch3) — the channel that actually dims this panel

Ten `uint64`s, little-endian, published once per backlight call:

| # | Field | Meaning |
|---|---|---|
| 0 | `schema` | 4 for this layout |
| 1 | `hasPtr` | 1 if the ACPI `MB00` byte mapped (physical `0xFE700BDF`) |
| 2 | `rawBrightness` | the value macOS handed the driver (0..65535) |
| 3 | `floor` | the minimum the driver will ever write (default 3, `-wexfloor=`) |
| 4 | `percent` | the OS value after inversion, i.e. slider position (0..100); raw pass-through when `-wexmap=0` |
| 5 | `level` | what was written to the byte: `floor + (100-floor)*percent/100` |
| 6 | `before` | byte value before this call |
| 7 | `wrote` | 1 if the byte changed on this call, 0 if it already matched |
| 8 | `after` | byte value after — must equal `level` when `wrote=1` |
| 9 | `writes` | running count of actual writes since boot |

How to read it in one line: `schema=4 hasPtr=1` means the channel exists; `wrote=1 after==level` means the write
landed; a panel that does not react with `hasPtr=1` and `after==level` means the byte is a copy, not the control —
and no further slider work is worth doing until that is resolved.

`schema=4 hasPtr=1 raw=6141 floor=3 percent=54 level=55 before=61 wrote=1 after=55 writes=165` is a healthy
sample: `3 + 97*54/100 = 55`, the previous value was 61, this call moved it.
