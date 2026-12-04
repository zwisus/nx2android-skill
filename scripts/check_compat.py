#!/usr/bin/env python3
"""仓库更新后自检：skill 文档里的假设是否还成立。

两个工具仓库持续更新，skill 里写的行号、版本、函数有无、目录结构、
CLI 子命令都会过时。本脚本把"文档的假设"与"仓库的实际"逐项对比，
输出 OK / CHANGED，更新完仓库跑一次即可知道哪些描述需要改。

用法:
    python check_compat.py              # 对比并报告
    python check_compat.py --json       # JSON 输出
    python check_compat.py --refresh    # 用当前实测值更新 .compat-baseline.json 基线

说明:
    - 不修改任何仓库，只读。
    - 路径全部靠 detect_env.py 探测，不写死盘符。
    - 行号类引用已尽量改成函数名定位；本脚本也检查文档里残留的旧行号。
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from detect_env import find_repo, find_adb

SKILL_ROOT = Path(__file__).resolve().parent.parent
BASELINE = SKILL_ROOT / ".compat-baseline.json"

# skill 文档当前写死的假设。仓库更新后若这些对不上，对应的文档段落要改。
EXPECTED = {
    "main_branch": "arm",
    "mtk_branch": "master",
    "ndk_revision": "27.2.12479018",
    "dotnet_major": "10",
    "python_min": "3.11",
    "main_dirs": ["android", "phone_tools", "launcher", "porter"],
    "mtk_dirs": ["gui", "porter"],
    "mtk_absent_dirs": ["android", "phone_tools"],
    "main_symbols": {
        "porter/phone_port.py": ["oodle_where", "device_oodle", "device_ue", "local_oodle_job"],
    },
    "mtk_symbols_present": {
        "porter/pipeline.py": ["device_oodle"],
    },
    "mtk_symbols_absent": {
        "porter/pipeline.py": ["device_ue"],
    },
    "cli_subcommands": ["doctor", "profiles", "inspect", "port", "install",
                        "devices", "config", "tools", "saves", "driver", "host"],
    "profile_count_main": 205,   # 文档写"约 205+"，低于此数或差距过大需复核
    "profile_count_mtk": 70,
}


def git(repo, args, timeout=60):
    try:
        p = subprocess.run(["git", "-C", str(repo)] + args, capture_output=True,
                           text=True, timeout=timeout, errors="replace")
        return p.returncode, (p.stdout or "").strip(), (p.stderr or "").strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, "", "git failed"


def read(path):
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def symbol_lines(text, symbol):
    """返回函数定义所在行号（1-based），找不到返回 []"""
    return [i + 1 for i, ln in enumerate(text.splitlines())
            if re.search(rf"^\s*def\s+{re.escape(symbol)}\s*\(", ln)]


def cli_subcommands(repo):
    try:
        p = subprocess.run([sys.executable, "-m", "porter", "--help"], cwd=str(repo),
                           capture_output=True, text=True, timeout=60, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return set()
    # argparse 把子命令列在 "{cmd1,cmd2,...}" 里
    out = (p.stdout or "") + (p.stderr or "")
    m = re.search(r"\{([a-z0-9_,]+)\}", out)
    if m:
        return set(m.group(1).split(","))
    return set(ln.strip().split()[0] for ln in out.splitlines()
               if re.match(r"^\s{2}[a-z][a-z0-9_-]*\s{2,}", ln))


def profile_count(repo):
    txt = read(Path(repo) / "README.md")
    m = re.search(r"count:ported\s*-->(\d+)\s*/\s*(\d+)<!--", txt)
    if m:
        return int(m.group(2))
    # 备用：数 profile 目录
    for d in (Path(repo) / "nxnative/dm/games", Path(repo) / "nxnative/dm/games"):
        if d.is_dir():
            return len([x for x in d.iterdir() if x.is_dir()])
    return None


def probe():
    main, mtk = find_repo("main"), find_repo("mtk")
    out = {"checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "repos": {}, "checks": []}

    def add(name, expected, actual, ok, note=""):
        out["checks"].append({"name": name, "expected": expected, "actual": actual,
                              "ok": bool(ok), "note": note})

    for role, repo in (("main", main), ("mtk", mtk)):
        if not repo:
            add(f"{role}_repo", "exists", "MISSING", False, "未找到仓库，先 clone 或设环境变量")
            continue
        rc, commit, _ = git(repo, ["log", "-1", "--format=%h %ci %s"])
        _, branch, _ = git(repo, ["branch", "--show-current"])
        out["repos"][role] = {"path": str(repo), "commit": commit, "branch": branch}
        add(f"{role}_branch", EXPECTED[f"{role}_branch"], branch,
            branch == EXPECTED[f"{role}_branch"])
        add(f"{role}_commit", "recorded", commit, True, "仅记录，供对比")

        dirs = [d.name for d in Path(repo).iterdir() if d.is_dir()]
        want_dirs = EXPECTED["main_dirs"] if role == "main" else EXPECTED["mtk_dirs"]
        absent = [] if role == "main" else EXPECTED["mtk_absent_dirs"]
        add(f"{role}_dirs_present", want_dirs, [d for d in want_dirs if d in dirs],
            all(d in dirs for d in want_dirs))
        if absent:
            found = [d for d in absent if d in dirs]
            add(f"{role}_dirs_absent", absent, found, not found,
                "这些目录出现了，'仅 PC 端'的描述可能已过时" if found else "")

    if main:
        tc = read(Path(main) / "porter/toolchain.py")
        m = re.search(r"NDK_REVISION\s*=\s*['\"]([\d.]+)['\"]", tc)
        v = m.group(1) if m else None
        add("ndk_revision", EXPECTED["ndk_revision"], v, v == EXPECTED["ndk_revision"],
            "setup.md 里的精确版本" if v else "未能从 toolchain.py 读出")
        m = re.search(r"DOTNET_MAJOR\s*=\s*(\d+)", tc)
        v = m.group(1) if m else None
        add("dotnet_major", EXPECTED["dotnet_major"], v, v == EXPECTED["dotnet_major"])
        req = read(Path(main) / "requirements.txt")
        m = re.search(r"Python\s+(\d+\.\d+)\s*or later", req)
        v = m.group(1) if m else None
        add("python_min", EXPECTED["python_min"], v, v == EXPECTED["python_min"],
            "requirements.txt 注释" if v else "未找到 Python 版本要求")

        for rel, syms in EXPECTED["main_symbols"].items():
            txt = read(Path(main) / rel)
            for s in syms:
                lines = symbol_lines(txt, s)
                add(f"main:{rel}:{s}", "exists", f"line {lines}" if lines else "MISSING",
                    bool(lines))

        cmds = cli_subcommands(main)
        add("cli_subcommands", EXPECTED["cli_subcommands"], sorted(cmds),
            all(c in cmds for c in EXPECTED["cli_subcommands"]) if cmds else False,
            "CLI 帮助里未解析到子命令" if not cmds else "")

        n = profile_count(main)
        add("profile_count_main", f"~{EXPECTED['profile_count_main']}+", n,
            n is not None and n >= EXPECTED["profile_count_main"] * 0.8,
            "仅描述性数字，增长是正常的" if n else "")

    if mtk:
        for rel, syms in EXPECTED["mtk_symbols_present"].items():
            txt = read(Path(mtk) / rel)
            for s in syms:
                lines = symbol_lines(txt, s)
                add(f"mtk:{rel}:{s}", "exists", f"line {lines}" if lines else "MISSING",
                    bool(lines))
        for rel, syms in EXPECTED["mtk_symbols_absent"].items():
            txt = read(Path(mtk) / rel)
            for s in syms:
                lines = symbol_lines(txt, s)
                add(f"mtk:{rel}:{s}", "absent", f"line {lines}" if lines else "absent",
                    not lines, "出现了：'mtk 无此函数'的文档说法需改" if lines else "")
        n = profile_count(mtk)
        add("profile_count_mtk", f"~{EXPECTED['profile_count_mtk']}+", n,
            n is not None and n >= EXPECTED["profile_count_mtk"] * 0.7,
            "仅描述性数字，增长是正常的" if n else "")

    # 检查文档里写死的旧行号（更新后会飘移）
    stale = []
    for f in SKILL_ROOT.rglob("*.md"):
        for i, ln in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for m in re.finditer(r"(phone_port|pipeline|toolchain|fetch)\.py:(\d+)", ln):
                stale.append(f"{f.relative_to(SKILL_ROOT)}:{i}: {m.group(0)}")
    add("doc_hardcoded_lines", "none", stale if stale else "none", not stale,
        "这些行号会随仓库更新失效，建议改成函数名定位" if stale else "")

    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--refresh", action="store_true", help="用实测值更新基线文件")
    args = ap.parse_args()
    data = probe()

    if args.refresh:
        BASELINE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"基线已更新: {BASELINE}")
        return 0

    bad = [c for c in data["checks"] if not c["ok"]]
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print("=== 仓库版本 ===")
        for role, r in data["repos"].items():
            print(f"  {role}: {r['commit']}  [{r['branch']}]  {r['path']}")
        print("\n=== 文档假设 vs 仓库实际 ===")
        for c in data["checks"]:
            mark = "OK     " if c["ok"] else "CHANGED"
            print(f"  {mark} {c['name']}: {c['actual']}")
            if not c["ok"]:
                print(f"         期望 {c['expected']}" + (f" — {c['note']}" if c["note"] else ""))
        if BASELINE.exists():
            try:
                old = json.loads(BASELINE.read_text(encoding="utf-8"))
                print("\n=== 与上次基线对比（commit 变化）===")
                for role, r in data["repos"].items():
                    prev = old.get("repos", {}).get(role, {}).get("commit", "?")
                    cur = r["commit"]
                    print(f"  {role}: {prev} -> {cur}" + ("  (已更新)" if prev != cur else "  (未变)"))
            except (OSError, ValueError):
                pass
        print(f"\n结论: {len(data['checks']) - len(bad)}/{len(data['checks'])} 项符合；"
              f"{len(bad)} 项需复核" + ("（更新完仓库跑一次，CHANGED 的就是要改文档的地方）" if bad else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
