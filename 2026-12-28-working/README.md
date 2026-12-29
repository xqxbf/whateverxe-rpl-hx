# 2026-12-28 可用状态备份（内屏点亮 + 硬件加速）

这是**已实测可用**的一套 EFI 状态：Intel 核显自驱内屏 2560×1600，Metal 硬件加速有效，独显未参与接管显示。

## 目录内容

| 文件 | 说明 | SHA-256（前 12 位） |
|---|---|---|
| `WhateverXe.kext/` | 手搓版驱动（patch1：去掉“PWM 捕获失败即否决原生点亮”） | `d54217b0816b` |
| `config.plist` | 与上述 kext 配套的 OpenCore 配置 | `f331eeaa2a86` |
| `AMFIAnchor` | 配套的 AMFI 锚点二进制，仅供对照 | — |
| `esp-kexts-list.txt` | 备份时刻 ESP `Kexts/` 目录下的完整清单 | — |
| `SHA256SUMS` | 上面两个关键文件的校验值 | — |

## 当时的关键状态

- 内屏 `MNG007DA5-1`（CSOT T3），2560×1600，HiDPI 缩放正常
- `PP_STATUS(0xC7200) = 0x80000008` → 面板电源时序完成
- `PP_CONTROL(0xC7204) = 0x67` → 电源开 + 背光使能
- PWM：`FREQ(0xC8254)=17777`、`DUTY(0xC8258)=4746`、`CTL(0xC8250)=0`（**PWM 输出未使能，亮度固定**）
- `MTLCreateSystemDefaultDevice()` 有效；流畅度与独显直连时期相当
- 亮度不可调：滑块/亮度键无视觉变化（待修，补丁 2 已写好但**未编译、未安装**）

## 回滚（一步）

```sh
# 挂载 OpenCore 所在 ESP（本机本次是 disk0s1，注意每次开机可能变化）
osascript -e 'do shell script "mkdir -p /Volumes/EFI; /sbin/mount -t msdos /dev/disk0s1 /Volumes/EFI" with administrator privileges'
sudo rm -rf /Volumes/EFI/EFI/OC/Kexts/WhateverXe.kext
sudo cp -R "<此目录>/WhateverXe.kext" /Volumes/EFI/EFI/OC/Kexts/
sudo cp "<此目录>/config.plist" /Volumes/EFI/EFI/OC/config.plist
```

## 另一份参照

- 官方原版 WhateverXe（0.9.0，hash `3f5af800b8da`）：`../official-wex/whateverxe-official/`
- 无 WEX 的“能亮但无加速”配置：`../../wex-tools/config.plist.bak-priigpu-20261228-1625`

## 根因备忘

`adlsCapturePanelPWM` 用 fuse 寄存器 bit `0x01000000` 作为“PWM 可用”判据，但 RPL-HX 上该寄存器读出 `0x8C000000`（bit24 = 0），判据永不成立 → 老代码 `return kIOReturnNotReady` 否决原生 `LightUpEDP` → 面板从不上电、全黑无背光。改为“失败退回原生”后即点亮。

## 源码与脚本

- 手搓源码树：`../../wex-src/wex-hand/WhateverXe-0.9.0/`
- 补丁脚本：`../../wex-src/apply_hand_patch.py`（patch1）、`apply_hand_patch2.py`（亮度，未启用）
- 取证脚本：`../../wex-tools/probe.py`
