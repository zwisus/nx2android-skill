#!/usr/bin/env python3
"""启动已移植的安卓游戏，抓取运行证据并汇总。

用法:
    python verify_game.py <包名> [--serial <adb serial>] [--adb <adb路径>]
                          [--wait 30] [--screenshot <输出png>]

输出: 进程是否存活、[RED] 行、帧率/渲染指标、启动崩溃、截图路径。
"""
import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

# 自动探测 adb（换电脑不写死）；同目录 detect_env.py 提供 find_adb
sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect_env import find_adb


def run(adb, args, timeout=60):
    """执行 adb 命令，返回 stdout+stderr 文本。"""
    try:
        p = subprocess.run([adb] + args, capture_output=True, text=True,
                           timeout=timeout, errors="replace")
        return (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return "[timeout]"
    except FileNotFoundError:
        return f"[adb not found: {adb}]"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("package", help="游戏包名, 如 org.nx2a.t0100ef601b038000")
    ap.add_argument("--serial", default="", help="adb serial, 多台设备时指定")
    ap.add_argument("--adb", default="", help="adb 路径（默认自动探测）")
    ap.add_argument("--wait", type=int, default=30, help="启动后等待秒数")
    ap.add_argument("--screenshot", default="", help="截图输出路径")
    args = ap.parse_args()

    adb = args.adb or (str(find_adb()) if find_adb() else "adb")
    if adb == "adb":
        print("警告: 未探测到 adb，尝试使用 PATH 中的 adb；可用 --adb 显式指定")
    prefix = ["-s", args.serial] if args.serial else []
    log_path = f"/sdcard/Android/data/{args.package}/files/log.txt"

    def adb_cmd(rest, timeout=60):
        return run(adb, prefix + rest, timeout)

    print("== 1. 清旧日志并启动 ==")
    adb_cmd(["shell", f"rm -f {log_path}"])
    print(adb_cmd(["shell", "monkey", "-p", args.package,
                   "-c", "android.intent.category.LAUNCHER", "1"]).strip()[-300:])

    print(f"\n== 2. 等待 {args.wait} 秒 ==")
    time.sleep(args.wait)

    print("\n== 3. 进程状态 ==")
    pid = adb_cmd(["shell", "pidof", args.package]).strip()
    # pidof 成功时只返回数字；adb 报错文本不算 PID
    pid_match = re.search(r"\b\d+\b", pid)
    pid = pid_match.group(0) if pid_match and "error" not in pid.lower() and "no devices" not in pid.lower() else ""
    print(f"PID: {pid or '无 — 进程未运行'}")

    print("\n== 4. 游戏日志 ==")
    log = adb_cmd(["shell", f"cat {log_path} 2>/dev/null"])
    if not log.strip():
        print("log.txt 为空或不存在")
    else:
        reds = [ln for ln in log.splitlines() if "[RED]" in ln]
        print(f"[RED] 行数: {len(reds)}")
        for ln in reds[:12]:
            print("  " + ln.strip()[:220])

        print("\n-- 渲染/帧率关键行 --")
        keywords = ("replay up to present", "replay per frame", "timing up to frame",
                    "on-screen up to frame", "adaptive frame rate", "audio suspended",
                    "menu opened")
        shown = 0
        for ln in reversed(log.splitlines()):
            if any(k in ln for k in keywords):
                print("  " + ln.strip()[:240])
                shown += 1
                if shown >= 8:
                    break
        if not shown:
            print("  未找到渲染/帧统计行 — 可能没进游戏或日志太短")

    print("\n== 5. 崩溃检查 (logcat) ==")
    lc = adb_cmd(["logcat", "-d", "-t", "300"])
    crashes = [ln for ln in lc.splitlines()
               if re.search(r"fatal|crash|tombstone|signal \d|abort", ln, re.I)
               and args.package.split(".")[-1] in ln.lower()]
    print("\n".join("  " + ln.strip()[:220] for ln in crashes[:8]) or "  无相关崩溃记录")

    if args.screenshot:
        print("\n== 6. 截图 ==")
        out = Path(args.screenshot)
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            p = subprocess.run([adb] + prefix + ["exec-out", "screencap", "-p"],
                               capture_output=True, timeout=60)
            if p.returncode == 0 and p.stdout:
                out.write_bytes(p.stdout)
                print(f"  截图已保存: {out} ({len(p.stdout)} bytes)")
            else:
                print("  截图失败")
        except Exception as e:
            print(f"  截图失败: {e}")

    print("\n== 结论 ==")
    ok = bool(pid) and "replay up to present" in log
    print("  成功: 进程存活且渲染在跑" if ok else
          "  未确认成功: 检查上面日志，或对照 references/verification.md")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
