# 工具链参考

## 两套工具仓库

**主次关系**：`nx2androidX` 是**主源码**（版本高、更新频繁、profile 多），所有移植默认用它；`nx2android-mtk` 是**参考库**（基于较早的上游、profile 少），**纯 PC 端工具**，唯一价值是补 Mali 兼容层，仅在 Mali 专属图形问题时参考/验证，不作为默认工具。

**架构差异（关键）**：两个仓库的移植发生位置不同——

- `nx2androidX`（nx2Arm）：**设备端原生移植为主**。仓库含 `android/`、`phone_tools/`、`launcher/`，手机 APK 自带 glibc rootfs 和 Linux 工具链，在设备上完成打包、着色器生成、host 编译，全程不需要电脑（README: "Porting, building and running all happen on the device — no computer"）。同时保留 `porter/` 支持 PC 端移植作为兼容路线。
- `nx2android-mtk`：**只有 PC 端**。目录仅 `gui/` + `porter/`，没有 `android/` 或 `phone_tools/`。打包、着色器生成、host 编译全部在 PC 上执行，再把 APK + 数据包 adb 推送到设备。其 Mali 修复代码是在 PC 端编译进 host 的。

| | `<REPO>`（**主源码**，探测） | `<MTK_REPO>`（**参考库**，探测） |
|---|---|---|
| GitHub 仓库 | `https://github.com/zFitness/nx2androidX.git` | `https://github.com/ak48835small/nx2android-mtk.git` |
| 分支 / 本地 checkout | `arm` / `<REPO>` | `master` / `<MTK_REPO>` |
| 目录结构 | `android/`、`phone_tools/`、`launcher/`、`porter/` 齐全 | 仅 `gui/` + `porter/`，无设备端代码 |
| 移植发生位置 | **设备端（主，无需电脑）+ PC 端（兼容）** | **仅 PC 端** |
| 定位 | 版本高、更新频繁、profile 多（约 205+），GPU 通吃 | Mali/联发科专项适配（约 70 profile），版本旧 |
| Mali 特殊处理 | 较新版本支持设备端解码 Oodle shader，实测天玑 9400 可跑 | BC 纹理 CPU 解码、gralloc 多 fd 探测、dc civac 缓存刷新等（PC 端编译进 host） |
| 实测 | 天玑 9400 (Mali-G925) 跑 Drova、八方旅人2 成功 | 天玑 8100 跑《渎神2》30–40 fps；八方旅人2 卡在 shader split（mtk 无 `device_ue()`，解不开 Unreal shader；详见 `shader_decode.md`） |
| 何时用 | **一切移植的默认工具，包括 Mali/天玑** | 仅主线在 Mali 上出专属图形问题时，参考其 `docs/MALI.md`/代码，或临时在 PC 上用它验证 |

两者共用同一份全局配置（`<CONFIG>`，由 `detect_env.py` 探测，Windows 在 `%APPDATA%/nx2android/`、Mac 在 `~/Library/Application Support/nx2android/`、Linux 在 `~/.config/nx2android/`），但 profile 目录各自独立，产物不通用。

## 从 GitHub 更新（以仓库为准）

本地目录只是 GitHub 上游的 checkout，profile 持续增长，移植前先同步：

```bash
cd "<skill目录>/scripts"
python update_tools.py            # 检查：当前提交、与上游的落后/领先提交数
python update_tools.py --pull     # 快进更新（--ff-only）
python update_tools.py --pull --force  # 本地有改动时 stash → pull → pop
```

首次换环境（本地目录不存在）：

```bash
git clone -b arm https://github.com/zFitness/nx2androidX.git <你选的目录>
git clone -b master https://github.com/ak48835small/nx2android-mtk.git <你选的目录>
```

克隆后设 `NX2ANDROIDX_DIR` / `NX2ANDROID_MTK_DIR` 环境变量指向它们，`detect_env.py` 即可找到。手动等价命令：`git -C <REPO> pull --ff-only origin arm`。

**pull 不影响的东西**：游戏文件在 `.gamedump/`（被 .gitignore 排除）、全局配置与签名密钥在 `AppData/Roaming/nx2android`，都不会被覆盖。**更新的好处**：profile 数量增加，之前 `--experimental` 才能试的游戏可能变成标准 profile；bug 修复也会进来。本地 commit 号后带 `-dirty` 表示有未提交改动，`--ff-only` 会拒绝，需先处理或用 `--force`。

## config.json 字段

```json
{
  "keys": "<你的 prod.keys 路径>",
  "ndk": "<探测到的 NDK 目录>",
  "dotnet": "",
  "adb": "<探测到的 adb 路径>",
  "out": "", "device": "", "language": ""
}
```

查看：`python -m porter config`。修改：编辑该文件，或用 `python -m porter config <键> <值>`（以实际 `--help` 为准）。签名密钥在同目录 `signing-key.json`，不要删除——换签名会导致已装 app 存档丢失。

## porter 子命令

```
doctor    检查工具链（Python 模块、NDK、.NET、adb、prod.keys、磁盘空间）
profiles  列出可移植游戏及其状态（playable / experimental）
inspect   <folder> 判断游戏文件夹能否移植、识别本体/更新/DLC
port      <folder> 生成 APK + 数据包，可 --install 直接装
install   <数据包目录> 安装 APK + 推送数据包到设备
devices   列出 adb 设备（有时读不到，直接用 adb devices -l 更稳）
tools     检查缺失工具链；--download 才真正下载（ndk/dotnet/adb 三样，约 3.5 GB）
config    查看/改配置
saves     游戏存档在设备与 PC 间导出/导入
driver    换设备的 Vulkan 驱动（重编 APK，不动存档）
host      把设备上的移植更新到新版 host（不动存档）
```

## port 常用参数

```
-k <keys>              prod.keys 路径
-o <dir>               APK/数据包输出目录（覆盖场景用新目录避开 safe-delete）
-p <version>           指定打包版本 v<N>（默认最新）
-l <lang>              游戏语言（默认 English）
--app-name <name>      桌面 app 名
--experimental         移植无 profile 的游戏
--alias-headroom <GB>  别名地址空间增量，解决 0x1803 错误（16 / 24）
--fps60                锁 60 帧（profile 自带或社区配置）
--touch                触屏游戏，虚拟手柄默认隐藏
--firmware <dir>       主机系统内容文件（游戏读系统字体等需要）
--shared-font <ttf>    中/韩文字体（单个静态 ttf）
--install              移植完直接安装
--device <serial>      指定 adb 设备
--progress lines|json|bar|off
```

## 设备信息

**设备信息因机器而异，不要假定固定设备**。用 `python scripts/detect_env.py` 拿当前连接的 serial，或 `adb devices -l` / `adb shell getprop ro.product.model`。实测过的设备（仅作参考，不代表你的设备）：天玑 9400 / Mali-G925-Immortalis（Android 17，15 GB 内存）跑 Drova、八方旅人2 成功；天玑 8100 跑《渎神2》30–40 fps。Mali GPU 走 CPU 解 BC 纹理，建议 8 GB 内存以上。

查看设备：

```bash
adb devices -l
adb shell getprop ro.product.model
adb shell getprop ro.mediatek.platform
```

## 已知能玩的游戏（本机已验证）

- OCTOPATH TRAVELER II（`org.nx2a.octopathtravelerii`）—— 天玑 9400 上成功安装运行。
- Drova - Forsaken Kin（`org.nx2a.t0100ef601b038000`）—— 实验性 profile + `--alias-headroom 24`，标题画面正常、约 60 fps。
- 设备上还装有：`org.nx2a.t010057d006492000`、`org.nx2a.finalfantasyresonanceasia`。
