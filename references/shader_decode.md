# 为什么有些游戏必须在设备上解码 shader

> 用户常问："PC 端解码不行、必须手机的解码器，有没有说明？"——有，README 和源码里都写得很清楚。本文给出准确机制与出处，避免把原因笼统说成"PC 解不开 Oodle"。

## 根本原因

移植器是把 Switch 游戏的 **arm64 原生代码**搬到安卓上跑。有些游戏的 shader 不以明文存在游戏文件里，而是**压缩/编码过，只有游戏自己的解码器能打开**——而这个解码器是 **Switch 的 ARM64 机器码**，x86/x64 的 PC 跑不了。所以解码这一步必须在 ARM64 设备上执行：

- **手机/平板端移植**：移植器本身就跑在设备上，解码器**就地运行**，无需 adb、无需第二台设备（`oodle_where()` 返回 `'local'`）。
- **PC 端移植**：移植器要把一个用 `build.py --exe` 编译的 host 可执行文件推到安卓设备，连带着重写后的游戏模块，让**游戏自己的解码器**在设备上跑完再把结果传回 PC（`oodle_where()` 返回 `'device'`，前提是 adb + 设备已连接）。

源码出处：主源码 `porter/phone_port.py`（**用函数名定位，别记行号**——仓库更新行号会变；需要时 `grep -n "def <函数名>" <REPO>/porter/phone_port.py`）：
- `oodle_where()`：`if on_android(): return 'local'; return 'device' if tools.get('adb') else None`
- `oodle_job()` / `oodle_result()`：job 文件用 `DMOJ` 格式，回答用 `DMOR`，解码后哪些条目含 BNSH shader 写回 split 的 decoded 目录。
- `device_oodle()` / `local_oodle_job()`：PC 端把 host 推到 `/data/local/tmp/nx2a-oodle`，`DM_OODLE_JOB=... ./dmhost mods` 执行；手机端则就地运行。

README 原文（在 README 里搜 "Oodle-compressed archives"）：
> Pokémon Legends: Arceus and Pokémon Legends: Z-A keep their shaders in Oodle-compressed archives, which only the game's own decoder can open. On the phone the port decodes them here — the phone is the ARM64 machine that runs the game's own code — so nothing else is needed. On the desktop tool the same decode runs on a device you plug in: have platform-tools (adb) ... and connect the device with USB debugging on before you click Port.

中文版见 `README.zh.md` 里的"着色器在 Oodle 压缩包里"条目。

## 需要设备解码的三类游戏（机制不同，别混为一谈）

| 类别 | 代表游戏 | 解码函数 | 数据格式 |
|---|---|---|---|
| Oodle 压缩归档 | 宝可梦 阿尔宙斯、Z-A（GFPAK / Trinity packs） | `device_oodle()` | `DMOJ`/`DMOR` job，4.4 GB 大 job 分段读，不整体入 RAM |
| Unreal shader code archives | 八方旅人 0、最终幻想共鸣（pak v11 / IoStore，UE 5.6） | `device_ue()`（**仅主线有**） | 多轮 rounds：每轮把待解流打包送设备，解出写入 `<version>/ue_shaders`，split 再读 |
| 启动自带 GLSLC 编译 | 火焰纹章 风花雪月、凯瑟琳 Full Body | `glslc_capture` | 输出不在任何游戏文件里，跑游戏自己的编译器现编 |

`device_ue()` 的函数注释（主源码 `porter/phone_port.py`，grep `def device_ue`）解释了**为什么 adb 都不够、必须设备端**：
> on the Mac that is the host over a pipe (OodleHost), which adb cannot carry (its stdin is not binary-safe on Windows, and a forward reset when both directions were busy). Here it runs in rounds instead...

也就是说 Unreal 那类解码是**交互式**的（多轮往返），PC 用 adb 管道传不稳，所以主线改成"多轮 + 断点续跑"的设备端流程；手机端移植则天然就在这台 ARM64 机器上。

## 与主源码 / 参考库（mtk）的关系——别搞错

**更正一个常见误解**：`nx2android-mtk` **不是"纯 PC 完全不能设备解码"**。核实源码：

- mtk 的 `porter/pipeline.py` **有 `device_oodle()`**（grep `def device_oodle`：用 adb 把 host 推到设备跑），所以 Oodle 那类（阿尔宙斯/Z-A）它在 PC 端也能解。
- mtk **没有 `device_ue()`**（grep `def device_ue` 无结果）——这才是它解不开 Unreal 系游戏的根因。它的 `pipeline.py` 里有 `blocked` 元组包含 `'ue_decode'`，报错："needs a step that boots the game in the Mac host ... which the Android port cannot run yet"。
- 《八方旅人2》在 mtk 上失败的日志原文：`the RomFS has Unreal paks, but there are no decoded shader code archives ... (the NSP script writes them)` + `shader_split.py exit code 1`。这属于 **UE shader 解码缺失**，不是"Oodle 解不开"。

**所以**：遇到 Unreal paks / shader split 失败 → 用**主线** `nx2androidX`（它有 `device_ue()`，优先设备端移植路线）；不要笼统说"Mali 所以解不开 Oodle"。

## 排错要点

- `shaders are in Oodle-compressed archives ... needs adb and the device` → PC 端移植时没连设备，或没开 USB 调试。连上设备重跑；或走设备端移植（无需 adb）。
- `no decoded shader code archives ... ue_shaders` → Unreal shader 没解出来。确认用主线且 profile 匹配；换设备端移植路线。
- 版本不匹配报错（`this dump is not the build the game profile registers ... needs the patches of the tested build`）→ 游戏自带解码器会 boot 游戏模块，必须用 profile 注册的那个版本，或给当前 build 注册补丁（`dm/tools/nso_fnmap.py`）。
- 解码中断（手机内存不足/App 被杀）→ UE 已解的流写在 `<version>/ue_streams/`，重跑会续，只补解剩余部分。
