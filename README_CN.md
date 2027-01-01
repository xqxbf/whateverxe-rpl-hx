# whateverxe-rpl-hx

[English](README.md) | 中文

在 [WhateverXe](https://github.com/b00t0x/WhateverXe) 0.9.0 之上的一组源码级补丁，让 Raptor Lake-HX 笔记本的内屏 eDP 面板在 macOS 下点亮。

| 平台 | 系统 | 状态 |
|---|---|---|
| i7-13650HX（RPL-HX）+ UHD 核显，eDP 内屏 2560×1600 | macOS 26.7.5 Tahoe（25G450） | 内屏点亮、HiDPI 正常、Metal 可用；**亮度可原生调节**（走固件的 EC 通道） |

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
| **p3-1** | `wrapADLSPanelBacklight` | **行为改动** | 改走真正的背光通道：写固件 ACPI `MB00` 区的那一字节（物理地址 `0xFE700BDF`），也就是 OEM `_BCM` 写的位置。同时加下限，让滑块到底不至于关灯；并把 OS 的占空比曲线反算回滑块位置后线性映射，使每一格亮度变化一致。发布 `WEXMbdfWrite` |
| p3-2 | `tests/fixtures/boot_argument_names.json` | 登记 | 把 `-wexmbdf`、`-wexfloor`、`-wexmap` 登记进上游的 boot-arg 命名空间测试，避免它误报 |

三个变体分别发 release：

- **`v0.1.0-lit`** —— 只打 patch1。内屏点亮、加速可用，背光停在面板默认电平。
- **`v0.1.0-smooth`** —— patch1 + patch2。显示状态相同，PWM 写入路径完整跑通；亮度依旧不可调。
- **`v0.2.0-brightness`** —— patch1 + patch2 + patch3。加上可用的原生亮度通道，带下限与线性手感。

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
| ACPI `MB00` 字节（`0xFE700BDF`） | 3..100，跟随滑块 | 真正让这块面板变暗的那条通道 |

打 patch3 之后的亮度实测：

| 事实 | 值 |
|---|---|
| 值从哪来 | ACPI `OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100)` 的第 `0xDF` 字节 —— 与 OEM `_BCM` 同一个字节 |
| 怎么够到 | `IOMemoryDescriptor::withPhysicalAddress`；该区是 `SystemMemory`，所以不需要任何 EC kext |
| 下限 | `level=3`（滑块 0.371 / OS 值 2580 是"最暗还能用"的位置）；0 是真的关背光 |
| 上限 | `level=100`，与 Windows 侧最亮分辨不出差别 |
| 手感 | 按滑块百分比线性映射，滑块每走 0.05 约 5 个 EC 点 |
| 迟滞 | EC 固件自己带渐变，画面比字节慢半拍；驱动侧无解 |

构建与测试状态：

| 检查项 | 结果 |
|---|---|
| 干净 0.9.0 + patch1 构建 | 通过，kext 约 1.98MB；与历史产物差 17 字节（LC_UUID + 版本串） |
| 干净 0.9.0 + patch1 + patch2 构建 | 通过；与历史产物差 328 字节，未追到逐字节一致 |
| 干净 0.9.0 + patch1 + patch2 + patch3 构建 | 通过，`e0ce6eae…`（1,984,672 B）；这份重放产物**尚未开机验证**，真机验证过的是 `6ebd18ae…`，那版还多两段后来证明没作用的实验代码 |
| 补丁重放一致性 | patch1+patch2+patch3 在全新的 0.9.0 检出上一次性打过去，每处替换都断言唯一匹配 |
| 上游 `tools/test.py` | 基线（干净 0.9.0）229 通过 / 0 失败；patch1+patch2 后 227 通过 / 2 失败；patch3 后仍是 **227 通过 / 2 失败** —— patch3 没有引入新失败，因为它的 boot-arg 已按规范登记 |
| 真机亮度 | 滑块能带动面板，下限 3 生效，记录 `schema=4 … level=55 after=55 wrote=1` |
| 真机 | FX607JV / RPL-HX / Tahoe 26.7.5 —— 见上表 |

## 当前部署下的 bug 与限制

按你踩到的概率排序。

1. **滑块比画面慢半拍。** EC 固件自己会在两个值之间渐变（单次大跳变也能看到淡入淡出），所以画面总是落后于刚写进去的字节。本机实测：单次写入 0.07 ms，61 个事件的拖动在 705 ms 内只写 34 次、末值正确 —— 慢的不是驱动，写得更快只会把 EC 要爬的目标排队。其余未结项一并记在 [#2](https://github.com/xqxbf/whateverxe-rpl-hx/issues/2)。
2. **亮度字节会跨重启保留。** 如果关机时停在 5%，下次开机就是 5% 起步；驱动只在滑块动的时候才重写。这是这条通道的正常行为，不是 bug。
3. **自动调节亮度重启后会自己变回开启**（`DisplayBrightnessAuto=1`），它会压住滑块上限、和手动设置打架。建议关掉；开着的时候顶段用不满。
4. **强制重启后，面板会先停在默认分辨率——这是正常的，不是 bug。** "是否恢复重启前打开的应用"那个提示跑在独立的显示会话里，用的是默认模式；应答它或者等计时结束，桌面会自己回到之前选好的 2560×1600。写在这里是因为第一眼看上去很像分辨率被重置了。
5. **上游两条单元测试是按设计失败的。** `adls_panel_pwm` 和 `display13_panel_runtime` 断言的正是本项目刻意去掉的行为。不是回归，也不要靠改测试来"修好"。
6. **重建产物与 release 里的二进制不是逐字节一致**（patch1+patch2 差 328 字节）。装自己构建的版本时自己记 `shasum`，不要把 hash 相等当验收标准。
7. **参考配置不能直接开机。** `MLB`/`ROM`/`SystemSerialNumber`/`SystemUUID` 都是占位符，这个占位状态从来没开过机。
8. **只验证过一台机器，而且这条路径上的唤醒不稳定。** 外接屏、雷电输出都没验证。
   熄屏 → 唤醒约 **1/5 概率**失败：14 次唤醒里 3 次黑屏，三种失败签名都落在
   `AppleIntelTGLGraphicsFramebuffer` 的唤醒重新初始化里，且失败后驱动不重试。这些补丁没碰唤醒路径，
   上游已有同类报告（[#399](https://github.com/b00t0x/WhateverXe/issues/399)、[#343](https://github.com/b00t0x/WhateverXe/issues/343)）。
   日志、统计与抓现场方法见 [#1](https://github.com/xqxbf/whateverxe-rpl-hx/issues/1)。
9. **GPU 命令流错误会无条件 panic。** `tglHostCSBFatal` 没有开关：一次被拒的 CSB 提交（`error=4`，`Error::Rejected`）就足以当场停机，栈落在加速器的中断上下文里。与背光工作无关，跟踪在 [#3](https://github.com/xqxbf/whateverxe-rpl-hx/issues/3)。
10. **`debug=0x100` 会让 panic 挂死。** 参考配置里已去掉；加回去就要接受 panic 时不自动重启、只能长按电源键。
11. **USB 端口映射不在范围内。** 如果某个走端口映射的内置设备（SD 读卡器等）消失，那属于另一条 USB 映射的线，不是这些补丁的问题。

## 最终总结

以下是 2027-01-01 收尾时的状态。三件事：结论站得住的几个定点、工作是怎么一步步推进的、以及能直接拿去用的操作。

### 逻辑定点

下面每一条都在本机实测过，顺序也是当初的推理顺序，每条都从候选集合里排除掉一个解释。

1. **面板不吃 PCH PWM。** 占空比 632→974 写进 `0xC8258` 且回读一致、`BXT_BLC_PWM_CTL` bit31 已置、`PP_CONTROL=0x67`、349 次亮度事件 —— 画面一动不动。"写没写进去"这条被排除：写进去了，只是这块 PWM 不驱动这块背光。
2. **固件自己的亮度字节确实存在。** 厂商系统里导出的 ACPI 表里有 `OperationRegion (MB00, SystemMemory, 0xFE700B00, 0x100)`，字段 `MBDF` 落在偏移 `0xDF`，DSDT 的 `_BCM` 写的就是它。物理地址 `0xFE700BDF`。
3. **它是 `SystemMemory` 而不是 `EmbeddedControl`。** ACPICA 本来就把它映射好了，`IOMemoryDescriptor` 直接够得到，不需要 EC kext —— 在一块没有任何 EC 驱动的板子上，这一步是决定性的。
4. **映射可用，而且没有别人在写。** 探针读到 `0x23`；把亮度强打 0.95 / 0.50 / 0.15，字节始终停在 `35`。
5. **写它，灯就动。** 第一次带写入的版本开机就变暗，因为上一轮把字节留在了 5% —— 这就是因果。之后滑块一动，`wrote=1 after==level`。
6. **这个字节是占空比百分比，0 是真的关灯。** 滑块拖到底背光会灭，所以下限只能由驱动来定，靠硬件是没有的。
7. **EC 自己带渐变**，所以驱动不需要做平滑，映射也可以直接线性。
8. **OS 给的是 `duty ≈ 滑块^4`**（20 点采样），必须先反算回滑块位置才有意义。
9. **自动调节亮度在跟滑块抢**（`AppleLMUController`/`SMCLightSensor`、`ACPI0008`）：设 1.0 五秒内被拽回 0.72。不是驱动在漂。

已关闭的死路：PCH PWM 那三个寄存器、`UTIL_PIN_CTL 0x48400`、DPCD `0x722`、`SSDT-PNLF` 的 `_BCM`、以及在亮度热路径里求值 ACPI（开机自旋死锁）。细节见 [`docs/06-native-brightness-ec.md`](docs/06-native-brightness-ec.md)。

### 处理流程

四轮实测迭代，每轮只回答一个问题，每轮都可回退：

1. **只读探针** —— 映射并读取，发布 `WEXMbdfWrite`，不写。回答"够不够得到"和"有没有别人在写"。
2. **带开关写入** —— 每次亮度事件写一次。回答"灯是不是跟着这个字节走"。
3. **加下限** —— `level = 下限 + (100 - 下限) * 百分比 / 100`，去掉开关、下限可配。回答"滑块底部还能不能用"。
4. **线性手感** —— 反算 OS 曲线、按滑块百分比线性映射，旧路径留在 `-wexmap=0` 后面。回答"走得匀不匀"。

代码之外，安装纪律比补丁本身更重要：构建 → 自检产物（`shasum`、确认该出现的记录名都在）→ 备份现役 kext 并校验备份 hash → 覆盖 → 校验安装后 hash → 到这里才重启，U 盘里留一份可用 EFI → 开机先读记录、跟预判对一遍，**再**去拖滑块。

### 可复操作

```sh
# 打补丁（顺序有依赖：p2 要 p1 的输出，p3 要 p2 的输出）
WEX_SRC=/path/to/WhateverXe-0.9.0
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py
python3 patches/apply_hand_patch3_ec_backlight.py
python3 patches/apply_hand_patch3_ec_backlight.py

# 编译与安装
cd "$WEX_SRC" && python3 tools/build.py --release
cd - && ./tools/install-kext.sh "$WEX_SRC/build/WhateverXe.kext"   # 会先备份现役 kext

# 开机后核对（10 个 uint64 小端：schema hasPtr raw floor pct level before wrote after writes）
ioreg -l -w0 | grep '"WEXMbdfWrite"'
```

运行时开关，不用重编：`-wexmap=0`（退回原样透传占空比）、`-wexfloor=N`（抬高下限，≤ 90，默认 3）、`-wexmbdf=1`（完全不写这个字节，记录照旧出现 —— 换新机器时验证"是不是这个字节"最快的手段）。

换一块板子重做时：先证明那边 PWM 通路也是死的，再从厂商系统导出 ACPI、找固件亮度方法写的那块区、先探针后写入、重新测那台机器的 OS 曲线，最后先开下限再开线性。完整清单在 [`docs/06-native-brightness-ec.md`](docs/06-native-brightness-ec.md)。

## 快速开始

```sh
# 1) 取源码
mkdir -p src && git clone --branch 0.9.0 https://github.com/b00t0x/WhateverXe src/WhateverXe-0.9.0
#    然后把 Lilu.kext 与 MacKernelSDK 放进 src/WhateverXe-0.9.0（见 docs/04）

# 2) 打补丁（顺序：p1 → p2 → p3）
python3 patches/apply_hand_patch.py
python3 patches/apply_hand_patch2.py
python3 patches/apply_hand_patch3_ec_backlight.py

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
docs/      根因、patch1、patch2、亮度（调查与方案）、构建安装、诊断属性
```

## 出处与许可

上游：[b00t0x/WhateverXe](https://github.com/b00t0x/WhateverXe)、[WhateverXe-Graphics](https://github.com/b00t0x/WhateverXe-Graphics)、[AMFIAnchor](https://github.com/b00t0x/AMFIAnchor)。血统：[acidanthera/WhateverGreen](https://github.com/acidanthera/WhateverGreen)、[acidanthera/Lilu](https://github.com/acidanthera/Lilu)、[acidanthera/MacKernelSDK](https://github.com/acidanthera/MacKernelSDK)。

BSD-3-Clause，保留上游版权声明；本仓库新增的补丁、脚本与文档同样以该许可发布。见 [LICENSE](LICENSE)。
