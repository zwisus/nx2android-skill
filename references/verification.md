# 运行验证：如何判断移植是否真的成功

安装完 APK 和数据包**不等于**能玩。必须启动、抓日志、看截图，才能下结论。

## 证据链（按可靠性排序）

1. **截图看到游戏画面** —— 最硬的证据。标题画面/菜单/场景任一即可。
2. **进程存活** —— `adb shell pidof <包名>` 有输出。
3. **游戏 log.txt 有渲染与帧统计** —— 说明 NVN→Vulkan 重放真的在跑，不是黑屏空转。
4. **logcat 无 fatal/crash** —— 排除启动即崩。

## log.txt 位置与关键行

路径：`/sdcard/Android/data/<包名>/files/log.txt`

启动前先删掉旧日志，避免读到上一次的：

```bash
adb shell "rm -f /sdcard/Android/data/<包名>/files/log.txt"
adb shell monkey -p <包名> -c android.intent.category.LAUNCHER 1
```

等待 25–35 秒后再读（游戏要解压/编译 shader）。

### 头部：环境与模块加载

```
[dm] nx2android 0.4.1 ... device <设备型号> (<代号>), SoC <芯片> ...
[dm] module main loads from .../mods/main.patched.bin
[dm] module subsdk0 loads from ...
[dm] module sdk loads from ...
```

看到三个模块都 loads、重定位完成，说明代码重写成功。

### `[RED]` 行分类

用 `adb shell "grep '\[RED\]' <log路径>"` 提取。并非所有 `[RED]` 都是致命错误：

- **致命**：`AllocateAddressRegion ... 0x1803`（地址空间不足，重新 port 加 `--alias-headroom`）；`provisional game profile` 伴随启动即崩（profile 猜测错误）。
- **可忽略**：`vertex streams stepping per N instances ... vertex_attribute_divisor`（GPU 兼容性提示）；`no heap check`（实验性 profile 常态）。
- **需关注**：`AllocateAddressRegion refused` 之外的 `[mem]` 拒绝、`shader` 编译失败、`fork/join` 异常。

### 尾部：渲染与帧统计（成功的核心指标）

```
[vk] replay up to present 600: draws 5060, passes 2384 ... presents shown 599, never drawn 0
[vk] replay per frame (last 600): 8 draws, replay 0.34 ms ... GPU busy 2.26 ms
[nvn] timing up to frame 600: frame time p50 16.75 / p95 18.77 ms ... GPU p50 2.51 ms
[nvn] on-screen up to frame 600: 300 frames, dropped 0 ...
[perf] adaptive frame rate: 60 fps, frame work p50 16.8 ms
```

判读：
- `presents shown` 持续增长、`never drawn 0` → 画面在正常提交。
- `frame time p50` 16.7 ms ≈ 60 fps；33 ms ≈ 30 fps。天玑 9400 上 Drova 实测 p50 16.75 ms、GPU 仅 2.5 ms，余量很大。
- `dropped 0` → 没丢帧。
- `audio suspended / menu opened: the game is paused` → 只是 app 切后台或截图时的自动暂停，不是崩溃。

### 崩溃日志

进程消失时：

```bash
adb logcat -d -t 300 | grep -iE "fatal|crash|signal|abort|tombstone"
```

## 截图

```bash
adb exec-out screencap -p > screen.png
```

用图片查看工具确认画面：标题Logo、菜单文字、场景、虚拟按键是否叠加正常。黑屏但有帧统计，多半是纹理/合成问题；连帧统计都没有，多半是重放没起来。

## 报告给用户的结论要包含

- 能否进游戏（标题画面/菜单/场景）。
- 实测帧率与 GPU 占用（引用 log.txt 的 p50 数字）。
- 产物路径（APK + 数据包）。
- 实验性 profile 的已知限制（深层内容未逐一测试）。
- 残留 `[RED]` 行的性质（致命/可忽略）。
