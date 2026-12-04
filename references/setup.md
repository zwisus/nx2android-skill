# 新电脑从零搭建（前置组件清单）

> 本 skill **不假设**目标电脑已装任何组件。换一台新电脑时，从这份清单逐项确认。
> 本文基于 `nx2androidX` arm 分支 `requirements.txt`、`porter/toolchain.py`、`porter/fetch.py` 与 `porter doctor` 的真实输出核对，不是凭印象。

## 先选路线：两条路线的组件完全不同

| 路线 | 在哪移植 | 需要的组件 | 适合 |
|---|---|---|---|
| **A. 设备端移植（推荐）** | 平板/手机本机 | 只有安卓设备 + 用户自己的 prod.keys + 游戏文件。**不需要电脑、不需要 adb、不需要 root** | 用户说"就在平板上弄"、PC 端 shader split 失败、没有 PC 或不想装工具链 |
| **B. PC 端移植** | 电脑 | 下面全套（Python + NDK + .NET SDK + adb + 密钥） | 游戏文件在电脑上、要电脑打包推送、需要自定义 profile/参数 |

**注意**：路线 A 的组件清单极短，别让用户在 PC 上白装一堆东西。路线 B 才需要下面全部内容。

---

## 路线 B：PC 端移植的完整前置清单

### 1. Python 3.11+（推荐 3.13）

`requirements.txt` 原文要求 `Python 3.11 or later`。依赖模块（`python -m pip install -r requirements.txt`）：

```
lz4  capstone  pillow  fonttools  pyyaml
backports.zstd        # Python < 3.14 才需要
pycryptodome          # NSZ/XCZ 解密必需
PySide6               # 仅 GUI（python -m gui）需要；CLI 的 python -m porter 不需要
```

`porter doctor` 会检查其中关键几项（lz4、capstone、pillow、pycryptodome、fontTools）。**CLI 移植可以不装 PySide6**。

### 2. Git

用于从 GitHub clone / 更新两个仓库。检查：`git --version`。

### 3. Android NDK r27c（精确版本 27.2.12479018）

- `toolchain.py` 里写死 `NDK_REVISION = '27.2.12479018'`（`r27c`）；host 是用这个版本编译测试的，其他版本"untested"。
- 查找顺序：配置里的 `ndk` → `NX2A_NDK`、`ANDROID_NDK_HOME/ROOT` → 常见安装位置（`<user dir>/toolchains/`、`$ANDROID_HOME/ndk/*`）。
- **自动获取**：`python -m porter tools --download`（会同时下 NDK、.NET SDK、platform-tools，约 3.5 GB 解压，接受 Google/Microsoft 许可）。
- 手动：从 developer.android.com/ndk/downloads 下载 r27c，配置 `ndk` 指向解压目录。

### 4. .NET SDK 10

- `DOTNET_MAJOR = 10`。PC 端**必须 SDK**（要编译两个 C# 工具 nx_extract / dmsh_xlate）；只有预编译工具时才 runtime 够用（那是设备端的情况）。
- 自动获取同上（`porter tools --download`），或手动从 dotnet.microsoft.com 装 SDK 10。
- 检查：`dotnet --list-sdks`，看到 10.x 即可。

### 5. platform-tools（adb）—— 仅"推送安装到设备"时需要

- 不装也能 `port` 出 APK + 数据包；但 `install`/验证/截图都需要 adb。
- 自动获取同上；手动从 developer.android.com 下 platform-tools。
- `doctor` 里 adb 是 **required=False**（不装不阻止打包），但本 skill 的标准流程要推送安装，所以**实际必需**。
- 例外：ARM64 Linux 主机（如手机）无法运行 Google 的 x86-64 adb，`fetch.py` 会跳过下载。

### 6. 用户自己的 prod.keys（工具不提供）

- 必须是用户**从自己 Switch 导出**的 `prod.keys`；`doctor` 检查文件存在且含 `master_key_00` 或 `header_key`（只读键名，不读值）。
- 单独一个 `title.keys` 改名成 `prod.keys` 会通过文件检查但解不开任何 NCA header——要提醒用户。
- **本 skill 绝不下载、不提供获取途径**。

### 7. 全局配置 `config.json`

位置（按平台自动建目录）：
- Windows：`%APPDATA%/nx2android/config.json`（即 `%APPDATA%\nx2android`，用户名因机器而异）
- macOS：`~/Library/Application Support/nx2android/`
- Linux：`~/.config/nx2android/`（或 `$XDG_CONFIG_HOME`）

`config.load()` 在文件不存在时返回空字典（不报错），所以新电脑第一次跑不会崩，但 `doctor` 会显示 keys/NDK/adb 缺失。用 `python -m porter config <键> <值>` 设置，或直接编辑文件：

```json
{
  "keys": "<用户自己的 prod.keys 绝对路径>",
  "ndk": "<toolchains/android-ndk-r27c 目录>",
  "dotnet": "",
  "adb": "<toolchains/platform-tools/adb.exe>",
  "out": "", "device": "", "language": ""
}
```

**签名密钥**：同目录的 `signing-key.json` 由打包脚本使用。换签名会导致已装 app 存档丢失——**新电脑上如果设备已有本工具装的 app，要把旧机器的 `signing-key.json` 拷过来**，否则覆盖安装会掉存档。这是新电脑迁移时最容易忽略的一项。

### 8. 磁盘空间

- `doctor` 的阈值是 `DISK_GB = 20`（20 GB 空闲）。
- 一个游戏的构建文件夹约需其自身体积的 2 倍；数据包本身几 GB。目标盘留 20 GB 以上。

### 9. 安卓设备（路线 B 的接收端）

- Android 8.0 (API 26)+；设备开启 **USB 调试**，adb 能连上（`adb devices -l` 见到设备）。
- 设备存储：启动需 1.5 GB 空闲（APK ~272 MB + 环境解压 ~700 MB），再加游戏数据包。
- GPU：Adreno 官方测试；Mali/天玑需 CPU 解 BC 纹理，慢且吃内存但本项目实测天玑 9400 可跑（见 troubleshooting）。
- MIUI/HyperOS 会拦截 `adb install`，需屏幕点授权或走 `pm install`（见 troubleshooting）。

---

## 一条命令自检（新电脑第一步）

在仓库根目录：

```bash
python -m porter doctor
```

逐行看：Python、Python modules、Pillow、pycryptodome、fontTools、Android NDK、.NET、adb、prod.keys、Disk space。全绿再往下走。

### 工具下载：内部已自带检测，不会重复下载

推荐流程（**先检测 → 再下载 → 复检**）：

```bash
python -m porter doctor            # 1. 先看缺什么（给人看）
python -m porter tools             # 2. 列出将要下载什么（只检查，不下载）
python -m porter tools --download  # 3. 真正下载——但只下缺失的
python -m porter doctor            # 4. 复检全绿
```

为什么不会重复下：`tools --download` 内部走 `cmd_tools → fetch.plan() → missing() → toolchain.checks()`，**先搜寻/检测**，只把 `doctor` 判定为 `not ok` 的工具（NDK r27c / .NET SDK 10 / adb）列入下载计划。全部齐全时输出 `nothing to download: every tool is there`。它是**幂等的，重复跑安全**——不用手动逐个判断哪些缺、也不用担心覆盖已装好的工具。

> ⚠️ **唯一会重复下载的陷阱**：`--only` 参数。
> `python -m porter tools --only ndk,adb --download` 会**跳过缺失检测、无条件重新下载**指定项（`fetch.plan(names)` 收到显式 names 时不再调用 `missing()`）。常规搭建**不要用 `--only`**，只在明确要重装/换版本某个工具时才用。

> 常见踩坑：`python -m porter tools`（不带 `--download`）**只检查、不下载**；输出 `nothing to download: every tool is there` 表示检测正常且工具已齐，不是检测失败。要真正下载必须显式带 `--download`。

---

## 路线 A：设备端移植的前置（极简）

1. 安卓设备 Android 8.0+，1.5 GB 空闲，开启安装未知来源应用。
2. 从 GitHub Releases 下载 `nx2arm-<版本>.apk`（约 272 MB）安装。
3. 首次启动 onboarding：存储授权 → 环境解压（约 700 MB）→ 导入用户自己的 `prod.keys`。
4. 游戏文件放到设备能被 app 读到的位置，Builds 页选文件 → Start a port，后台跑完从 Library 运行。
5. **不需要** PC、adb、root、NDK、.NET SDK、Python。profile 从 Release 的 profiles 包导入（或厚包自带）。
6. Mali/天玑：设备端路线不拒绝 Mali（PC 端 install 步骤会按名字拒绝），所以 Mali 设备优先考虑路线 A。

---

## 换电脑迁移检查表

**第一步永远是探测，不要凭记忆写路径**：在 skill 目录运行 `python scripts/detect_env.py --check`。它自动找出仓库、adb、config、prod.keys 和已连接设备；找不到时给出修复命令。可用环境变量 `NX2ANDROIDX_DIR` / `NX2ANDROID_MTK_DIR` / `ADB` / `NX2A_HOME` 显式指定，绕过自动探测。文档里的 `<REPO>` / `<MTK_REPO>` / `<ADB>` / `<CONFIG>` / `<KEYS>` 都是占位符，用探测到的真实值替换。

- [ ] Python 3.11+ 与 `pip install -r requirements.txt`（CLI 可跳过 PySide6）
- [ ] Git；从 GitHub clone 两个仓库（分支 `arm` / `master`），clone 到任意目录后设 `NX2ANDROIDX_DIR` / `NX2ANDROID_MTK_DIR`
- [ ] `python -m porter tools --download` 装齐 NDK r27c / .NET SDK 10 / adb
- [ ] `config.json` 里 keys / ndk / adb 路径改成新机器上的
- [ ] **把旧机器的 `signing-key.json` 拷到新机器**（否则覆盖安装掉存档）
- [ ] `python -m porter doctor` 全绿
- [ ] 设备 USB 调试开启、`adb devices -l` 可见
- [ ] 若走设备端路线：跳过以上大部分，只需 APK + prod.keys + 游戏文件
