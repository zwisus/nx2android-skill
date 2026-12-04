#!/usr/bin/env python3
"""检查并更新 nx2android 系列工具仓库（以 GitHub 上游为准）。

用法:
    python update_tools.py                 # 只检查：本地版本 vs 上游，是否落后
    python update_tools.py --pull          # 拉取快进更新（--ff-only，不覆盖本地改动）
    python update_tools.py --pull --force  # 强制同步到上游（先 stash 本地改动，慎用）

说明:
    - 游戏文件在 .gamedump/（被 .gitignore 排除），git pull 不会碰它们。
    - 全局配置与签名密钥在 AppData/Roaming/nx2android，不在仓库里，pull 不影响。
    - 更新后 profile 数量会增加，新游戏可能从“无 profile”变成“可移植”。
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

# 换电脑不写死盘符：优先环境变量，其次探测常见位置（detect_env.py）
sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect_env import find_repo

REPOS = [
    {
        "name": "nx2androidX",
        "path": Path(os.environ.get("NX2ANDROIDX_DIR") or find_repo("main") or Path.cwd() / "nx2androidX"),
        "url": "https://github.com/zFitness/nx2androidX.git",
        "branch": "arm",
        "note": "profile 多、GPU 通吃，默认首选",
    },
    {
        "name": "nx2android-mtk",
        "path": Path(os.environ.get("NX2ANDROID_MTK_DIR") or find_repo("mtk") or Path.cwd() / "nx2android-mtk"),
        "url": "https://github.com/ak48835small/nx2android-mtk.git",
        "branch": "master",
        "note": "Mali/联发科专项适配",
    },
]


def git(repo, args, timeout=120):
    p = subprocess.run(["git", "-C", str(repo)] + args,
                       capture_output=True, text=True, timeout=timeout,
                       errors="replace")
    return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pull", action="store_true", help="执行快进更新")
    ap.add_argument("--force", action="store_true",
                    help="有本地改动时先 stash 再 pull 再 pop（慎用）")
    args = ap.parse_args()

    overall_ok = True
    for r in REPOS:
        name, path = r["name"], r["path"]
        print(f"\n=== {name} ({r['note']}) ===")
        print(f"GitHub: {r['url']}  [{r['branch']}]")
        print(f"本地:   {path}")

        if not path.exists():
            print(f"  [跳过] 本地不存在。首次使用请 clone:")
            print(f'  git clone -b {r["branch"]} {r["url"]} "{path}"')
            overall_ok = False
            continue

        rc, out, err = git(path, ["rev-parse", "--abbrev-ref", "HEAD"])
        if rc != 0:
            print(f"  [跳过] 不是 git 仓库: {err}")
            overall_ok = False
            continue
        branch = out
        print(f"  当前分支: {branch}" + ("" if branch == r["branch"] else f" (期望 {r['branch']})"))

        rc, out, _ = git(path, ["log", "-1", "--format=%h %ci %s"])
        print(f"  当前提交: {out}")

        rc, out, err = git(path, ["status", "--porcelain"])
        if out:
            print(f"  [注意] 有本地改动（{len(out.splitlines())} 项），pull 需谨慎:")
            for ln in out.splitlines()[:6]:
                print("    " + ln)

        rc, out, err = git(path, ["fetch", "origin"], timeout=180)
        if rc != 0:
            print(f"  [错误] fetch 失败: {err[:200]}")
            overall_ok = False
            continue

        rc, out, _ = git(path, ["rev-list", "--left-right", "--count",
                               f"HEAD...origin/{r['branch']}"])
        try:
            behind, ahead = out.split()
        except ValueError:
            behind = ahead = "?"
        print(f"  与上游差异: 落后 {behind} / 领先 {ahead} 个提交")

        if not args.pull:
            print("  (检查模式；加 --pull 执行更新)")
            continue

        if behind == "0":
            print("  已是最新。")
            continue

        if args.force:
            git(path, ["stash", "push", "-m", "update_tools auto-stash"])
        rc, out, err = git(path, ["pull", "--ff-only", "origin", r["branch"]], timeout=180)
        if args.force:
            git(path, ["stash", "pop"])
        if rc == 0:
            print(f"  更新成功: {out[:200]}")
            print("  提示: profile 已刷新，重新 inspect 新游戏可能有 profile 了。")
        else:
            print(f"  [失败] pull 未成功: {err[:200]}")
            print("  若有本地改动，先手动处理，或用 --force（会 stash/pop）。")
            overall_ok = False

    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
