# whateverxe-rpl-hx

[English](README.md) | 中文

在 [WhateverXe](https://github.com/b00t0x/WhateverXe) 0.9.0 之上的一组源码级补丁，让 Raptor Lake-HX 笔记本的内屏 eDP 面板在 macOS 下点亮。

| 平台 | 系统 | 状态 |
|---|---|---|
| i7-13650HX（RPL-HX）+ UHD 核显，eDP 内屏 2560×1600 | macOS 26.7.5 Tahoe（25G450） | 内屏点亮、HiDPI 正常、Metal 可用；**亮度不可调** |

## 上游项目

| 项 | 内容 |
|---|---|
| 项目 | [b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe) —— 衍生自 [WhateverGreen](https://github.com/acidanthera/WhateverGreen) 的 Lilu 插件，为部分 Intel Xe-LP 核显适配 Apple 图形驱动 |
| 使用版本 | **0.9.0**（tag `0.9.0`，commit `6a92835`）—— 补丁的匹配串只针对这个版本 |
| 配套 | [WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics) 0.4.6（framebuffer/加速载荷）、[AMFIAnchor](https://github.com/b00t0x/AMFIAnchor) 及其 injector |
| 框架 | [acidanthera/Lilu](https://github.com/acidanthera/Lilu) ≥ 1.7.2，必须排在 WhateverXe 之前 |
| 构建 SDK | [acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK) |
| 上游支持矩阵 | Tiger Lake-U、Alder Lake-N/H/P/S、Raptor Lake-U 已在硬件验证；**Alder Lake-HX 与 Raptor Lake-S/HX 的内屏属于"预期可用、未在硬件上验证"** —— 本仓库就是补这个空白的一份实测数据 |
| 许可 | BSD-3-Clause（`Copyright (c) 2018, vit9696`），原文保留 |

本仓库**只包含**补丁、脚本、文档与参考配置，不分发上游源码或二进制。

## 为什么要打这个补丁

上游把"面板上电"绑在"PWM 捕获成功"上：

```cpp
if (!adlsCapturePanelPWM(controller)) return kIOReturnNotReady;   // 否决整条点亮序列
```

而 `adlsCapturePanelPWM` 要求 fuse 寄存器 `0x42000` 的 bit24（`0x01000000`）为 1。RPL-HX 上这颗寄存器读出 **`0x8C000000`**，bit24 恒为 0 → 判据永远不成立 → 原生 `LightUpEDP` 序列不执行 → 面板从不上电，全黑无背光。

完整分析见 [`docs/00-root-cause-panel-black.md`](docs/00-root-cause-panel-black.md)。

### 改了哪些地方

| # | 位置 | 性质 | 内容 |
|---|---|---|---|
| p1-1 | `tglApplyPanelTiming` | 诊断（行为等价） | 一个 `return` 拆成 24 道可观测闸门 → `WEXPanelTimingReject` |
| p1-2 | 新增 `tglPanelPowerSnapshot` | 诊断（只读） | 点亮序列前后各采一次 PP_STATUS/PP_CONTROL/PWM |
| p1-3 | `adlsPanelPWMTarget` | 诊断（行为等价） | 16 道闸门拆分，失败写 `WEXPanelPWMTargetReject` |
| p1-4 | `adlsCapturePanelPWM` | 诊断 | 发布原始 wells/fuse/period/control → `WEXPanelPWMCapture` |
| **p1-5** | `wrapADLSLightUpEDP` | **行为改动** | PWM 捕获失败不再否决点亮，降级执行原生序列并记录 `WEXLightUpEDPRecord` |
| **p1-6** | `wrapADLSPanelBacklight` | **行为改动** | 算不出占空比时退回原生背光处理，不再返回 `kIOReturnNotReady` |
| **p2-1** | `adlsCapturePanelPWM` | **行为改动** | 采信有效的实时周期，fuse 只作兜底 |
| **p2-2** | `wrapADLSPanelBacklight` | **行为改动** | 写 duty 前若 `BXT_BLC_PWM_CTL` bit31 未置则置位；记录调用序号与回读值 |

两个变体分别发 release：

- **`v0.1.0-lit`** —— 只打 patch1。内屏点亮、加速可用，背光停在面板默认电平。
- **`v0.1.0-smooth`** —— patch1 + patch2。显示状态相同，PWM 写入路径完整跑通；亮度依旧不可调。

## 配置：哪些能照抄，哪些要重做

### 同机型（FX607JV）可直接复用 —— 确定可行

本机实测通过，可以原样照抄：

| 项 | 值 | 状态 |
|---|---|---|
| `Kernel > Add` 顺序 | Lilu → WhateverXe → AMFIAnchor injector | 确定 |
| boot-args | `keepsyms=1 nvfb=1 nvaccel=1 nvfbheads=4 -nvkmsnosmooth nvrmacpibl=1 -vi2c-force-polling -allow3d -disablegfxfirmware -igfxdvmt` | 确定（不带 `debug=0x100`） |
| `csr-active-config` | `03080000` | 确定 |
| SMBIOS | `MacBookPro16,2` | 确定 |
| DVMT | 固定 60MB → 需要 `-igfxdvmt` + `framebuffer-stolenmem=0000C003` | 确定 |
| patch1 效果 | 内屏 2560×1600 点亮、Metal 可用、`PP_STATUS=0x80000008`、`PP_CONTROL=0x67` | 确定 |

### 换机型 —— 理论可行，路径成立但未上机

同一条代码路径，逻辑上讲得通，**没有在除本机外的任何机器上验证**：

| 项 | 依据 | 状态 |
|---|---|---|
| 其他 RPL-HX 笔记本的 eDP 内屏 | 同代硅的 fuse 行为一致、走同一个 `adlsCapturePanelPWM` 路径 | 理论可行 |
| patch1 的"降级到原生"策略 | 原生序列不依赖 WEX 就能给面板上电，所以去掉否决不是面板特有的 | 理论可行 |
| patch2 的实时周期采信 | 取决于该机 firmware/donor 是否写出了有效的 `0xC8254`；若某机启动时 period 为 0，patch2 会回落到 fuse 闸门，行为等同 patch1 | 理论可行 |
| RPL-S / ADL-HX 的内屏 | 上游同样列为未验证，本项目的证据不覆盖 | 理论可行 |

### 必须按机器重做

不要跨机型照抄：

| 项 | 原因 |
|---|---|
| `framebuffer-stolenmem` / DVMT 处理 | 取决于该机 BIOS 的 DVMT 设置（96MB 时两者都不需要） |
| 面板接线（ddi、VBT、link rate） | 来自本机 VBT；映射错了要么不亮，要么亮错屏 |
| `-vi2c-force-polling`、触摸板/I2C、音频布局 | 主板相关设备，不在本项目范围 |
| USB 端口映射 | 另一条线（Tahoe 端口表规则、每控制器 15 口上限），刻意**不**放进本仓库 |
| SMBIOS 的序列号/MLB/UUID | `MacBookPro16,2` 对 RPL-HX 仍然适用，但身份值必须是自己的 |

## 目前效果

内屏 `MNG007DA5-1`（CSOT T3），2560×1600，HiDPI 缩放正确，Metal 设备有效，流畅度与独显直连时期相当（主观感受，未量化）。

| 寄存器 | 值 | 含义 |
|---|---|---|
| `PP_STATUS`（`0xC7200`） | `0x80000008` | 面板电源时序完成 |
| `PP_CONTROL`（`0xC7204`） | `0x67` | 电源开 + 背光使能 |
| `PWM FREQ`（`0xC8254`） | 17777（点亮版）/ 19200（流畅版） | 约 1000Hz，由 donor 写入 |
| `PWM CTL`（`0xC8250`） | `0`（点亮版）/ `0x80000000`（流畅版） | 总使能位 |
| `fuse`（`0x42000`） | `0x8C000000` | bit24 = 0，上游闸门恒假 |

构建与测试状态：

| 检查项 | 结果 |
|---|---|
| 干净 0.9.0 + patch1 构建 | 通过，kext 约 1.98MB；与历史产物差 17 字节（LC_UUID + 版本串） |
| 干净 0.9.0 + patch1 + patch2 构建 | 通过；与历史产物差 328 字节，未追到逐字节一致 |
| 补丁重放一致性 | patch1+patch2 的输出与当初手工改过的源码树逐行一致 |
| 上游 `tools/test.py` | 基线（干净 0.9.0）229 通过 / 0 失败；打完两个补丁 227 通过 / 2 失败（`adls_panel_pwm`、`display13_panel_runtime`）—— 正好是被改语义的两个函数，见 [`patches/README.md`](patches/README.md) |
| 真机 | FX607JV / RPL-HX / Tahoe 26.7.5 —— 见上表 |

## 当前部署下的 bug 与限制

按你踩到的概率排序。

1. **亮度调不了。** 链路是全通的（349 次亮度事件；占空比 632→974 写入且回读一致；CTL bit31 已置），画面纹丝不动 —— 这块面板的背光不由 PCH PWM 控制。剩下两条通道（eDP AUX 的 DPCD `0x720`、EC/ACPI `_BCM`）都属于大改，有把能亮的配置弄回黑屏的现实风险。详见 [`docs/03-brightness-not-adjustable.md`](docs/03-brightness-not-adjustable.md)
2. **上游两条单元测试是按设计失败的。** `adls_panel_pwm` 和 `display13_panel_runtime` 断言的正是本项目刻意去掉的行为。不是回归，也不要靠改测试来"修好"。
3. **重建产物与 release 里的二进制不是逐字节一致**（patch1+patch2 差 328 字节）。装自己构建的版本时自己记 `shasum`，不要把 hash 相等当验收标准。
4. **参考配置不能直接开机。** `MLB`/`ROM`/`SystemSerialNumber`/`SystemUUID` 都是占位符，这个占位状态从来没开过机。
5. **只验证过一台机器，而且这条路径上的唤醒不稳定。** 外接屏、雷电输出都没验证。
   熄屏 → 唤醒约 **1/5 概率**失败：14 次唤醒里 3 次黑屏，三种失败签名都落在
   `AppleIntelTGLGraphicsFramebuffer` 的唤醒重新初始化里，且失败后驱动不重试。这些补丁没碰唤醒路径，
   上游已有同类报告（[#399](https://github.com/b00t0x/WhateverXe/issues/399)、[#343](https://github.com/b00t0x/WhateverXe/issues/343)）。
   日志、统计与抓现场方法见 [#1](https://github.com/xqxbf/whateverxe-rpl-hx/issues/1)。
6. **`debug=0x100` 会让 panic 挂死。** 参考配置里已去掉；加回去就要接受 panic 时不自动重启、只能长按电源键。
7. **USB 端口映射不在范围内。** 如果某个走端口映射的内置设备（SD 读卡器等）消失，那属于另一条 USB 映射的线，不是这些补丁的问题。

## 快速开始

```sh
# 1) 取源码
mkdir -p src && git clone --branch 0.9.0 https://github.com/b00t0x/WhateverXe src/WhateverXe-0.9.0
#    然后把 Lilu.kext 与 MacKernelSDK 放进 src/WhateverXe-0.9.0（见 docs/04）

# 2) 打补丁（先 p1；p2 可选且依赖 p1）
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py

# 3) 编译
cd src/WhateverXe-0.9.0 && python3 tools/build.py --release && cd ../..

# 4) 安装（会先备份现有 kext）
sudo tools/install-kext.sh src/WhateverXe-0.9.0/build/WhateverXe.kext
```

源码不在默认位置时用 `WEX_SRC=/path/to/WhateverXe-0.9.0`。完整依赖、OpenCore 前置条件与回滚方式见 [`docs/04-build-and-install.md`](docs/04-build-and-install.md)。

## 目录

```
patches/   补丁脚本（对 0.9.0 源码的定点替换）与理由
tools/     probe.py 取证、install-kext.sh 安装、backup-esp.sh 备份
config/    脱敏的 OpenCore 参考配置、boot-args 差异、kext 清单
machines/  单机型事实（面板、SMBIOS、boot-args、寄存器读数）
docs/      根因、patch1、patch2、亮度调查、构建安装、诊断属性
```

## 出处与许可

上游：[b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe)、[WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics)、[AMFIAnchor](https://github.com/b00t0x/AMFIAnchor)。血统：[acidanthera/WhateverGreen](https://github.com/acidanthera/WhateverGreen)、[acidanthera/Lilu](https://github.com/acidanthera/Lilu)、[acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK)。

BSD-3-Clause，保留上游版权声明；本仓库新增的补丁、脚本与文档同样以该许可发布。见 [LICENSE](LICENSE)。
