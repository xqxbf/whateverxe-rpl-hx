# 2026-12-28 最流畅状态备份（patch2 / 亮度仍未通）

这是**当前最流畅**的一套状态：核显自驱内屏 2560×1600 + Metal 加速，日常操作流畅度超过独显直连时期。

## 目录内容

| 文件 | 说明 | SHA-256（前 12 位） |
|---|---|---|
| `WhateverXe.kext/` | 手搓版 patch2（PWM 采信实时周期 + 自动置使能位） | `80ccfe180db8` |
| `config.plist` | 配套 OpenCore 配置（与 2026-12-28-working 相同） | `f331eeaa2a86` |
| `AMFIAnchor` | 配套 AMFI 锚点二进制，仅供对照 | — |
| `esp-kexts-list.txt` | 备份时刻 ESP `Kexts/` 清单 | — |

## 亮度问题：已查清，但没解决

macOS 的亮度事件**确实走到了驱动**，PWM 寄存器**也确实在变**，只是面板不响应：

- `WEXBacklightRecord = [calls=349, captured=1, targeted=1, computed=1, brightness=3327, duty=974, period=19200, polarity=0]`
- `WEXPWMWrite = [349, 3327, 974, 19200, 0, CTL前=0x80000000, 需使能=0, 写后DUTY=974]`
- `TGLBacklightPWM = [1, 350, 写入974, CTL=0x80000000, FREQ=19200, 读回974]`

即：PWM 已使能（bit31=1）、频率 1000Hz、占空比随滑块从 632 变到 974，**画面亮度纹丝不动**。

`AppleBacklightDisplay` 挂在 `IGPU@2/AppleIntelFramebuffer@0/display0`（不是 ACPI 的 PNLF），所以走的确实是 framebuffer → PCH PWM 这条链路。结论：**这台机器的背光不由 PCH PWM 控制**，剩下两条可能通道：

1. **eDP AUX 背光（DPCD 0x720 / VESA display control）** — 需要驱动层发 AUX 事务，改动量大
2. **EC / ACPI `_BCM`** — 需要正确的 PNLF 与 EC 方法，ASUS 机型常用

两条都属于“大改 + 有把能亮的系统弄黑的风险”，收益只是能调亮度，因此按用户意见**暂停**。

## 回滚（一步）

```sh
# ESP 每次开机盘号可能变，用 diskutil list 找带 EFI/OC 的那个分区
/usr/sbin/diskutil list
osascript -e 'do shell script "mkdir -p /Volumes/ESP; /sbin/mount -t msdos /dev/diskXs1 /Volumes/ESP" with administrator privileges'
sudo rm -rf /Volumes/ESP/EFI/OC/Kexts/WhateverXe.kext
sudo cp -R "<此目录>/WhateverXe.kext" /Volumes/ESP/EFI/OC/Kexts/
sudo cp "<此目录>/config.plist" /Volumes/ESP/EFI/OC/config.plist
```

## 备份谱系

| 快照 | kext hash | 状态 |
|---|---|---|
| `2026-12-28-working` | `d54217b0…` | 内屏点亮 + 加速，亮度不可调 |
| `2026-12-28-smooth`（本目录） | `80ccfe18…` | 同上，PWM 使能已确认，最流畅 |
| `official-wex/whateverxe-official` | `3f5af800…` | 官方原版（内屏全黑） |

## 相关脚本

- 源码：`../../wex-src/wex-hand/WhateverXe-0.9.0/`（patch1 + patch2 已就位）
- 补丁：`../../wex-src/apply_hand_patch.py`、`apply_hand_patch2.py`
- 取证：`../../wex-tools/probe.py`
- 备份/安装：`../../wex-tools/backup_named.sh`、`install_patched_wex.sh`
