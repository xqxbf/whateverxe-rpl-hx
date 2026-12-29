# WhateverXe 核显点亮备份（ASUS TUF F16 / RPL-HX）

这是一份**实测可用**的黑苹果核显状态备份：Intel 核显自己驱动内屏 2560×1600，Metal 硬件加速有效，独显不接管显示。仓库里只有 kext 二进制、配套 OpenCore 配置和说明文档，**不含驱动源码**（源码树不在这台机器上）。

## 机器

| 项 | 值 |
|---|---|
| 机型 | ASUS TUF Gaming F16（FX607JV） |
| CPU | i7-13650HX（Raptor Lake-HX） |
| 核显 | Intel UHD Graphics（iGPU，接内屏） |
| 独显 | RTX 4060 Laptop（Ada，未参与显示） |
| 内屏 | MNG007DA5-1（CSOT T3），2560×1600 |
| 系统 | macOS 26.7.5 Tahoe（build 25G450） |
| 引导 | OpenCore（config 见各目录） |

## 目录

```
2026-12-28-working/   点亮 + 加速，最终采用的一份
2026-12-28-smooth/    同代更早一版，作为对照
config-20261228-night/ 当晚改引导参数的记录（config 备份 + bootargs diff）
official-wex/         官方原版 WhateverXe 0.9.0，只作对照
```

每个备份目录里都有：`WhateverXe.kext/`（驱动）、`config.plist`（配套 OC 配置）、`AMFIAnchor`（锚点二进制，仅对照）、`esp-kexts-list.txt`（备份时 ESP 里 Kexts 的完整清单）、`SHA256SUMS`（校验值）、`README.md`（当时的状态记录）。

## 为什么原来点不亮

`adlsCapturePanelPWM` 拿 fuse 寄存器 bit `0x01000000` 当“PWM 可用”的判据，但 RPL-HX 上这颗寄存器读出 `0x8C000000`，bit24 恒为 0，判据永远不成立 → 老代码直接 `return kIOReturnNotReady`，把原生 `LightUpEDP` 否决掉 → 面板从不上电，全黑无背光。

补丁 1 的做法是“PWM 捕获失败就退回原生点亮路径”，改完立刻出画面。这就是 `2026-12-28-working` 里那份 kext。

## 现在的能力边界

- 内屏正常点亮，2560×1600，HiDPI 缩放正常，Metal 可用，流畅度和独显直连时期相当
- `PP_STATUS(0xC7200) = 0x80000008`、`PP_CONTROL(0xC7204) = 0x67`，面板电源时序完成、背光使能
- **亮度还调不了**：`PWM FREQ=17777 / DUTY=4746 / CTL=0`，PWM 输出没使能，亮度固定。补丁 2 写好了但没编译没装，属于未完成项

## 怎么用

把对应目录里的 `WhateverXe.kext` 和 `config.plist` 覆盖到 OpenCore 的 ESP：

```sh
# 挂载 ESP（盘号每次开机可能变，先 diskutil list 确认）
osascript -e 'do shell script "mkdir -p /Volumes/EFI; /sbin/mount -t msdos /dev/disk0s1 /Volumes/EFI" with administrator privileges'

sudo rm -rf /Volumes/EFI/EFI/OC/Kexts/WhateverXe.kext
sudo cp -R <本仓库>/2026-12-28-working/WhateverXe.kext /Volumes/EFI/EFI/OC/Kexts/
sudo cp <本仓库>/2026-12-28-working/config.plist /Volumes/EFI/EFI/OC/config.plist
```

**先备份自己原来的 `config.plist`**。这份配置是给 FX607JV 这一台调的，换机型不能直接用。

## 隐私说明（重要）

发布前我把 `config.plist` 里 PlatformInfo 的 `MLB`、`ROM`、`SystemSerialNumber`、`SystemUUID` 全换成了占位值（`REPLACE-ME-MLB` 这类）。你要拿它开机，得先填回自己生成的值，否则 iServices 之类会出问题。

同时没上传原始 `.tar.gz`：里面是同样的内容，但带着我改之前的原始序列号。

## 已知局限

- 只在这台 FX607JV + macOS 26.7.5 上验证过，别的机型不保证
- 亮度调节没做完，见上
- 雷电、休眠这些没在这份备份的范围内
