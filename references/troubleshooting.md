# 移植排错对照表

按报错原文搜索本文件定位。

## 排错时的仓库使用原则

主源码是 `zFitness/nx2androidX`（版本高、更新频繁），`nx2android-mtk` 只是补 Mali 短板的参考库。遇到 Mali 专属图形问题（黑屏/2 FPS、网格拉伸伪影、shader 编译失败）时：先用主源码更新到最新尝试；仍不行再读 `<MTK_REPO>/docs/MALI.md` 与其修复代码（BC 纹理解码、gralloc 多 fd、dc civac），把思路应用到主线，或临时切 mtk 验证问题是否出在 Mali 兼容层。**不要因为设备是 Mali 就直接换成 mtk**——它 profile 少、版本旧，主线在天玑 9400 上已实测可跑。

## 移植阶段（porter port）

### `AllocateAddressRegion +... refused (0x1803)` / `no free range that large left in the alias region`

默认 4 GB 别名地址空间不够。加 `--alias-headroom 16` 重跑，仍不够改 `--alias-headroom 24`（本机 Drova 用 24 解决）。重跑若触发批量删除保护，用 `-o` 输出新目录。

### `no game profile for <titleID>` / `this game is not supported yet`

游戏无 profile。加 `--experimental`，工具会勘察游戏文件猜测临时 profile。日志会打印 `[RED] provisional game profile: values guessed ...`，属正常提示，不代表失败。实验性 profile 可能能进标题画面但深层内容（战斗/存档/过场）有问题，需逐项验证。

### `shader split` 失败：`the RomFS has Unreal paks, but there are no decoded shader code archives ... ue_shaders`

Unreal 引擎游戏的 shader 在 Oodle 压缩归档里，只有**游戏自身的 ARM64 解码器**能打开——x86 PC 跑不了这段代码，所以解码必须在安卓设备上执行。**完整机制、三类游戏差异与源码出处见 `references/shader_decode.md`**。

- 主源码 `nx2androidX` 有 `device_ue()`（`porter/phone_port.py`，grep `def device_ue` 定位），专为 Unreal 的多轮交互式解码设计；也支持设备端移植（porter 跑在手机上，解码器就地运行，无需 adb）。PC 端则用 adb 把解码器推到设备上跑。
- `nx2android-mtk` 有 `device_oodle()`（Oodle 归档能解），但**没有 `device_ue()`**——它的 `pipeline.py` 里 `blocked` 元组包含 `'ue_decode'`，所以 Unreal 系游戏会报"needs a step that boots the game in the Mac host"。《八方旅人2》在 mtk 上失败的日志原文：`the RomFS has Unreal paks, but there are no decoded shader code archives`，属于 UE shader 解码缺失，**不是"Oodle 解不开"**。

> 以上"有/无某函数"的结论会随仓库更新变化。两个仓库更新后跑 `python scripts/check_compat.py`，若某函数状态变了会报 CHANGED，届时需改这段。

结论：遇到 Unreal paks / `no decoded shader code archives` / shader split 失败，**用主线 `nx2androidX` 的设备端移植路线**，或 PC 端保持 adb 连接设备；不要笼统归因于"Oodle"或"Mali"。

### `no heap check: it boots the game in the Mac host`

实验性 profile 的常态提示：没做堆校验，保留猜测的堆 key。不是错误。

### `[vk] [RED] vertex streams stepping per N instances: VK_KHR_vertex_attribute_divisor ...`

Mali/部分 GPU 上 vertex divisor 的兼容性提示。Drova 实测有此行但渲染、帧率正常，可忽略；只有画面明显错乱时才深究。

### 覆盖旧数据包触发 `[safe-delete][SAFE_DELETE_BULK_CONFIRM_REQUIRED]`

porter 要删旧数据包里几千个文件，被批量删除保护拦住。用 `-o <新目录>` 输出，不去覆盖。

### 跨盘硬链接失败 `Invalid cross-device link`

`.gamedump` 在 F:，下载目录在 E:，无法硬链接。直接 `cp` 复制（F: 空间充足时）。

## 安装阶段（porter install / adb）

### `INSTALL_FAILED_USER_RESTRICTED: Install canceled by user`

MIUI/HyperOS 拦截 adb install，弹窗一闪而过，无人点确认。用 pm install 绕过：

```bash
ADB="<ADB>"
"$ADB" push "<apk>" "//data/local/tmp/<App>.apk"
"$ADB" shell pm install -r //data/local/tmp/<App>.apk
```

Git Bash 里设备路径必须写成 `//data/local/tmp/...`（单斜杠会被当成 Windows 本地路径）。之后仍用 `porter install` 推数据包，它检测到 APK 已装会跳过安装。

### `no device` / `List of devices attached` 为空

确认 USB 调试已开、数据线能传数据。先 `adb devices -l`；MIUI 需在开发者选项里开「USB 调试（安全设置）」才允许 adb 安装。porter 的 `devices` 子命令有时读不到，直接用 adb 判断更可靠。

### 签名冲突 `INSTALL_FAILED_UPDATE_INCOMPATIBLE` / 换签名

同一包名用不同签名装过：`porter install --replace-signer`（会删旧存档，先告知用户），或手动 `adb uninstall <包名>` 再装（同样丢存档）。存档可用 `porter saves export <游戏>` 先备份。

## 运行阶段（看 log.txt）

### `AllocateAddressRegion refused (0x1803)` 出现在游戏 log.txt

同移植阶段，说明打包时没加 `--alias-headroom`，重新 port 并加大。

### 游戏进程启动后立刻消失

看 log.txt 末尾与 logcat：`adb logcat -d -t 300 | grep -iE "fatal|crash|signal|abort"`。实验性 profile 猜测错误常导致此类崩溃，可尝试删除 `.gamedump/<App>/<titleID>_build/profile/<titleID>` 让工具重新勘察，或换工具分支。

### 中/韩文显示 `???`

PC 工具加 `--shared-font <单个 .ttf>`（不要 .ttc，静态字体比可变字体稳；可变字体曾导致《超级马力欧 奥德赛》启动崩溃）。

### 游戏要读系统字体却崩溃（如《路易吉洋馆3》）

加 `--firmware <固件目录>` 指向主机系统内容文件（NAND SYSTEM Contents/registered 里的 .nca）。

### 卸载 app 会丢存档

这是工具设计：存档存在 app 私有目录。卸载前用 `porter saves export <游戏>` 导出。
