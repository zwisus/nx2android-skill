---
name: switch-game-to-android
description: 把任天堂 Switch 游戏（NSP/XCI/NSZ/XCZ，含更新与 DLC）移植成 Android APK + 数据包，并通过 adb 安装到安卓设备（含小米/MIUI 等会拦截 adb install 的设备）。当用户要求「移植 NS/Switch 游戏到安卓」「打包 APK 和数据包」「推送/安装到平板或手机」「用 nx2android / nx2androidX / nx2android-mtk 移植游戏」时使用。主源码是更新频繁的 zFitness/nx2androidX（支持设备端原生移植无需电脑，一切移植默认用它），ak48835small/nx2android-mtk 是纯 PC 端工具、仅作补 Mali 短板的参考库；从 GitHub 同步更新后移植以拿到最新 profile；本技能提供新电脑从零搭建（组件清单）、完整流程、踩坑修复与验证方法。
agent_created: true
---

# Switch 游戏移植到 Android

## 概述

把用户**自己从游戏机导出**的 Switch 游戏文件（本体 + 更新 + DLC）用 `nx2android` 系列工具移植成安卓原生 APK + 数据包，安装到 adb 连接的安卓设备，并验证能否进入游戏。

工具不是模拟器：游戏自身的 arm64 代码在安卓上原生运行，host 层顶替 Switch 系统服务，NVN 图形调用重放到 Vulkan。带 profile 的游戏开箱即用；没有 profile 的游戏可走 `--experimental` 自动猜测（不保证能玩）。

**边界（必须遵守）**：只处理用户自带、声明为从自己设备导出的游戏文件和 `prod.keys`。不下载游戏、密钥或固件，不提供获取途径，不把密钥/数据包发给第三方。

## 工具来源：主源码 + 参考库

**工具以 GitHub 仓库为权威来源，本地目录只是 checkout。** profile 数量持续增长，移植前先同步更新，原本"无 profile"的游戏可能就支持了。

**路径约定（换电脑必读）**：本文档中的 `<REPO>` = 主仓库 checkout 目录，`<MTK_REPO>` = mtk 仓库目录，`<ADB>` = adb 可执行文件，`<KEYS>` = 你自己的 prod.keys。这些**都不是固定路径**——换电脑后先运行 `python scripts/detect_env.py --check`（在 skill 目录）自动探测，拿到的实际值替换占位符；也可用环境变量 `NX2ANDROIDX_DIR` / `NX2ANDROID_MTK_DIR` / `ADB` 显式指定。不要把本机旧的盘符和用户名带过去。

**主次关系（务必遵守）**：

- **主源码 — `zFitness/nx2androidX`（arm 分支，本机 `<REPO>`）**：版本更高、更新频繁、profile 最多（约 205+）。**两条移植路线都支持**：
  - **设备端移植（推荐）**：仓库自带 `android/`、`phone_tools/`、`launcher/`，手机 APK 内嵌 glibc rootfs 与 Linux 工具链，在设备上直接完成打包/生成着色器/编译 host，**无需电脑**（README 原文："Porting, building and running all happen on the device — no computer"）。
  - **PC 端移植**：也保留 `porter/`，可在电脑上用 CLI 打包 APK + 数据包再 adb 推送。
  - GPU 通吃，天玑 9400 上 Drova 与八方旅人2 都已实测跑通。**所有移植默认用它，包括 Mali/天玑**。
- **参考库 — `ak48835small/nx2android-mtk`（master 分支，本机 `<MTK_REPO>`）**：**纯 PC 端工具**（只有 `gui/` + `porter/`，没有 `android/`、`phone_tools/`），基于较早的上游（shirai91/nx2android），profile 少（约 70）。它的移植/打包/着色器生成都在 PC 上执行。**唯一价值是补齐 Mali 兼容层**：BC 纹理 CPU 解码、gralloc 多 fd 探测、dc civac 缓存刷新、旧 Mali 采样器上限诊断。不是对等备选，**仅在 Mali 专属图形问题出现时读它的实现或临时用它验证**；profile 和 bug 修复都落后于主线。

遇到 Mali 专属问题（BC 纹理、gralloc 拷贝导致的黑屏/2 FPS、网格拉伸伪影、shader 编译失败）时：先查 `references/troubleshooting.md`，再读 mtk 仓库的 `docs/MALI.md` 与对应修复代码（这些修复在 mtk 里是 PC 端编译进 host 的），把思路/补丁应用到主线的设备端或 PC 端流程，或临时用 mtk 在 PC 上移植验证问题是否出在 Mali 兼容层。

| 角色 | 仓库 | 分支 | 本机 checkout | 移植发生位置 | 定位 |
|---|---|---|---|---|---|
| **主源码** | `https://github.com/zFitness/nx2androidX.git` | `arm` | `<REPO>`（探测） | **设备端（主）+ PC 端（兼容）**，无需电脑 | 版本高、更新频繁、profile 多，GPU 通吃，**默认用于一切移植** |
| **参考库** | `https://github.com/ak48835small/nx2android-mtk.git` | `master` | `<MTK_REPO>`（探测） | **仅 PC 端**（`gui/` + `porter/`，无设备端） | 仅补 Mali 短板（BC 纹理 CPU 解码、gralloc 多 fd、缓存刷新），Mali 专属问题时参考 |

移植前先检查/更新（游戏文件在 `.gamedump/`、配置在 AppData，均不受 git pull 影响）：

```bash
cd "<skill目录>/scripts" && python update_tools.py            # 检查本地 vs 上游，是否落后
python update_tools.py --pull                                 # 快进更新到上游最新
python check_compat.py                                        # 更新后自检：文档假设 vs 仓库实际
```

`check_compat.py` 会在仓库更新后核对分支、版本常量、目录结构、关键函数有无、CLI 子命令、profile 数量。报 CHANGED 的项就是文档需要改的地方（详见下方的"仓库更新的影响与自检"）。

首次换环境、本地目录不存在时，从 GitHub clone：

```bash
git clone -b arm https://github.com/zFitness/nx2androidX.git <你选的目录>
git clone -b master https://github.com/ak48835small/nx2android-mtk.git <你选的目录>
```

克隆后设 `NX2ANDROIDX_DIR` / `NX2ANDROID_MTK_DIR` 指向它们，探测脚本即可找到。也可直接 `git -C <REPO> pull --ff-only origin arm` 手动更新。若提交记录旁有 `-dirty`（本地改动），`--ff-only` 会拒绝，用 `update_tools.py --pull --force`（会 stash/pop）或先手动处理。

porter CLI：在仓库根目录执行 `python -m porter <子命令>`（`doctor / profiles / inspect / port / install / devices / config / tools / saves / driver / host`）。

**⚠️ 新电脑不要假设组件齐全**：先读 `references/setup.md` 逐项确认。必需组件——Python 3.11+ 及其模块（`pip install -r requirements.txt`，CLI 可跳过 PySide6）、Git、Android NDK **r27c (27.2.12479018)**、**.NET SDK 10**、platform-tools (adb)、用户自己的 `prod.keys`、20 GB 空闲磁盘、开启 USB 调试的设备。缺 NDK/.NET/adb 用 **`python -m porter tools --download`**（不是裸 `tools`，那个只检查不下载）。它内部先检测、只下缺失项，重复跑安全；**不要用 `--only`**，那会跳过检测、无条件重下指定项（仅重装时用）。配置在 `%APPDATA%/nx2android/config.json`（Mac/Linux 见 setup.md）；**换电脑必须把旧机器的 `signing-key.json` 拷过来**，否则覆盖安装会丢存档。自检命令 `python -m porter doctor` 全绿再往下走。

> 用户若走**设备端移植路线**（主源码推荐，手机 APK 内嵌全部工具链），以上 PC 组件基本都不需要——只需安卓设备 + 用户自己的 prod.keys + 游戏文件，详见 `references/setup.md` 路线 A。不要让用户白装工具链。

## 仓库更新的影响与自检

两个工具仓库会持续更新，skill 里引用的东西有的会过时：

| 引用类型 | 更新后风险 | 应对 |
|---|---|---|
| 源码行号 | **高**——一改代码就飘移 | 文档已全部改成**函数名定位**（`grep -n "def <函数名>"`），不写行号 |
| "某函数有/没有"（如 mtk 无 `device_ue`） | 中——上游可能补上 | 跑 `check_compat.py` 会报 CHANGED |
| 版本常量（NDK r27c、.NET 10、Python 3.11+） | 中——上游可能升级 | `check_compat.py` 核对 `toolchain.py`/`requirements.txt` |
| 目录结构（主线有 `android/`、mtk 无） | 中——架构可能变 | `check_compat.py` 核对目录 |
| 分支名 / 仓库 URL | 低 | `check_compat.py` 核对分支 |
| CLI 子命令 / 参数 | 低——核心接口稳定 | `check_compat.py` 核对帮助输出；用前可 `--help` 确认 |
| profile 数量（约 205 / 70） | 一定会过时，但只是描述 | 增长正常，不必改文档 |
| 本地未提交改动 | 与更新相伴 | `update_tools.py --pull --force`（stash→pull→pop）处理 |

**规则**：每次 `update_tools.py --pull` 之后**必须**跑 `python scripts/check_compat.py`。CHANGED 的项按提示改对应文档段落，改完在 skill 仓库提交。首次用 `python check_compat.py --refresh` 存基线，之后报"与上次基线对比"能看出 commit 变化。

## 工作流决策树

1. **检查前置（先看现有还是新电脑）**：
   - **先探测环境**：`python scripts/detect_env.py --check`（在 skill 目录）拿到 `<REPO>` / `<MTK_REPO>` / `<ADB>` / `<CONFIG>` / `<KEYS>` 的实际值。**不要沿用旧电脑的盘符和用户名**。
   - **判断**：仓库目录是否存在、`porter doctor` 是否全绿。缺东西说明是新环境 → **必须先按 `references/setup.md` 装齐组件**（Python 模块 + NDK r27c + .NET SDK 10 + adb + 用户自己的 prod.keys + 20 GB 空闲 + USB 调试设备），别跳过。
   - 已有环境：`python update_tools.py --pull` 同步 GitHub 上游（拿到最新 profile），再确认 `porter doctor` 全绿、adb 连着设备、磁盘空间够（一个游戏约需 2 倍体积）。
   - 若用户走设备端路线：跳到 `references/setup.md` 路线 A，不装 PC 组件。
2. **判断游戏**：`porter inspect` 看有没有 profile。
   - 有 profile → 标准流程（第 4 步不加 `--experimental`）。
   - 无 profile → 加 `--experimental`（临时 profile 靠勘察猜测，可能起不来）。
3. **判断 GPU（不改变主源码选择）**：`porter devices` 或 `adb shell getprop` 看设备。
   - **一律先用主源码 `<REPO>`**——无论 Adreno 还是 Mali/天玑（实测天玑 9400 可跑）。
   - 只有主线在 Mali 上出现专属图形问题（BC 纹理、gralloc 拷贝致黑屏/2 FPS、网格拉伸伪影、shader 编译失败）时，才去**参考** `<MTK_REPO>` 的 `docs/MALI.md` 与修复代码，把思路应用到主线，或临时切 mtk 验证。
   - 两者的 config 共用，但 profile 与产物不通用；mtk 版本旧、profile 少，不作为默认工具。
4. **移植 + 安装 + 验证**：按下面步骤走，遇错查 `references/troubleshooting.md`。

## 标准流程

主源码有两条移植路线，按场景选：

- **PC 端 `porter` CLI（下面详述的流程）**：本机已装好工具链，适合已有游戏文件在电脑上、要快速产出 APK + 数据包并 adb 推送的场景；本机 Drova 与八方旅人2 都是这么做的。
- **设备端移植（主源码推荐路线）**：在手机上安装 `nx2androidX` 的 Release APK，走 onboarding（存储授权 → 环境解压约 700 MB → 导入 prod.keys），在 Builds 页选游戏文件点 "Start a port"，后台完成后从 Library 直接运行。**无需电脑、无需 root、无需 adb**，且游戏自带的 ARM64 shader 解码器（Oodle / Unreal / GLSLC）就地运行。遇到 shader split 失败、Unreal paks、或用户希望"就在平板上弄"时走这条。机制与源码出处见 `references/shader_decode.md`。

### 1. 准备游戏目录

按项目规范，游戏文件放 `<REPO>/.gamedump/<App>/`（`<App>` 是 app 名，如 `Drova`）。同盘用硬链接（省空间），跨盘只能 `cp`。本体、更新、DLC 放一起，porter 自动识别。

```bash
mkdir -p "<REPO>/.gamedump/<App>"
cp "<下载目录>/[titleID].nsz" "<REPO>/.gamedump/<App>/"
cp "<下载目录>/[UPD]...nsz" "<REPO>/.gamedump/<App>/"
```

### 2. inspect

```bash
cd "<REPO>" && python -m porter inspect -k "<prod.keys路径>" ".gamedump/<App>"
```

确认识别到本体、更新版本、语言；注意它是否提示 `no game profile`。

### 3. port（生成 APK + 数据包）

```bash
cd "<REPO>" && python -m porter port \
  -k "<prod.keys路径>" \
  [--experimental] \
  --app-name "<游戏名>" \
  [--alias-headroom 24] \
  [--fps60] [--touch] \
  --progress lines \
  ".gamedump/<App>"
```

- `--experimental`：无 profile 时必须加。
- `--alias-headroom 16|24`：出现 `AllocateAddressRegion ... 0x1803` / alias region 不够时加，先 16 再 24。
- 常用可选：`--fps60`（锁 60 帧）、`--touch`（触屏游戏）、`--firmware <目录>`（游戏要读系统字体等内容时）、`--shared-font <ttf>`（中/韩文显示 `???` 时）、`--external-display`、`--native-keyboard`。
- **重跑覆盖旧数据包会触发 safe-delete 批量删除确认**：加 `-o ".gamedump/<App>/out2"` 输出到新目录，规避覆盖。

产物：`<输出目录>/<App>.apk`（几 MB）与 `<App>-data/`（几 GB）。

### 4. install（安装 + 推送数据包）

优先用 porter 一站式安装：

```bash
cd "<REPO>" && python -m porter install \
  --device <serial> --progress lines \
  "<输出目录>/<App>-data"
```

若报 `INSTALL_FAILED_USER_RESTRICTED: Install canceled by user`（MIUI/ HyperOS 拦截 adb install，需屏幕手点授权），改用 pm install 绕过：

```bash
ADB="<ADB>"
"$ADB" push "<apk>" "//data/local/tmp/<App>.apk"     # Git Bash 下设备路径用双斜杠
"$ADB" shell pm install -r //data/local/tmp/<App>.apk
# 然后仍用 porter install 推数据包（它会检测已装 APK）
```

### 5. 验证（关键，别跳过）

启动并抓运行日志，判断是真能玩还是只装不跑：

```bash
ADB="<ADB>"
"$ADB" shell "rm -f /sdcard/Android/data/<包名>/files/log.txt"
"$ADB" shell monkey -p <包名> -c android.intent.category.LAUNCHER 1
sleep 30
"$ADB" shell pidof <包名>                     # 有 PID = 进程活着
"$ADB" shell "grep '\[RED\]' /sdcard/Android/data/<包名>/files/log.txt"
"$ADB" shell "tail -15 /sdcard/Android/data/<包名>/files/log.txt"
"$ADB" exec-out screencap -p > screen.png      # 截图确认画面
```

判断标准见 `references/verification.md`。用 `scripts/verify_game.py` 可自动完成启动、等待、日志与截图汇总。

### 6. 收尾

向用户报告：能否进游戏、实测帧率、产物路径、已知限制（实验性 profile 的深层内容未测）。询问是否清理 `.gamedump` 下的重复文件与失败数据包。

## 资源

- `references/setup.md`：**新电脑从零搭建**——两条路线各自的组件清单、Python 模块/NDK r27c/.NET SDK 10/adb/prod.keys/配置/签名密钥/迁移检查表。换环境第一步必读。
- `references/shader_decode.md`：**为什么有些游戏必须在设备上解码 shader**——三类游戏（Oodle / Unreal / GLSLC）的机制、源码出处（`device_oodle` / `device_ue` / `oodle_where`）、主线与 mtk 的真实差异。
- `references/troubleshooting.md`：错误 → 修复对照表（0x1803、MIUI 拦截、safe-delete、shader split、缺字体等）。
- `references/verification.md`：如何读运行日志判断成功，帧率/GPU/丢帧等指标含义，`[RED]` 行如何分类。
- `references/toolchains.md`：两套工具链差异、config 字段、常用参数全表。
- `scripts/detect_env.py`：**换电脑第一步**——自动探测仓库/adb/配置/prod.keys/设备，`--check` 给出缺失项与修复命令；`--json` 供脚本引用。
- `scripts/update_tools.py`：检查/从 GitHub 更新两套工具仓库（`--pull` 快进，`--force` 处理本地改动），仓库位置由探测/环境变量决定，不写死盘符。
- `scripts/check_compat.py`：**仓库更新后自检**——核对文档假设（分支/版本/目录/函数有无/CLI/profile 数），报 CHANGED 指出要改的文档段落；`--refresh` 存基线。
- `scripts/verify_game.py`：自动启动游戏、等待、拉取日志并汇总关键指标与截图。
