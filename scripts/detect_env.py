#!/usr/bin/env python3
"""探测本机 nx2android 环境：仓库位置、adb、配置文件、prod.keys、连接的设备。

换电脑后不要假设任何路径——运行本脚本拿到实际值，再填到 SKILL.md 的占位符里。

用法:
    python detect_env.py                 # 打印 KEY=VALUE（可直接被其他脚本引用）
    python detect_env.py --json          # JSON 输出
    python detect_env.py --check         # 逐项 ok/missing + 修复提示

探测优先级（仓库）:
    1. 环境变量 NX2ANDROIDX_DIR / NX2ANDROID_MTK_DIR
    2. 当前目录及其父目录（仓库就在附近时）
    3. 用户主目录下常见位置
    4. Windows 各盘符根目录下的常见位置
    （识别特征：目录下同时存在 porter/ 与 requirements.txt / README.md）

探测优先级（adb）:
    1. 环境变量 ADB / NX2A_ADB
    2. PATH 里的 adb
    3. 配置文件 config.json 的 adb 字段
    4. %APPDATA%/nx2android/toolchains/platform-tools/adb.exe 及各 SDK 常见位置
"""
import argparse
import json
import os
import shutil
import string
import subprocess
import sys
from pathlib import Path

REPO_MARKERS = ("porter", "requirements.txt")
COMMON_DIRS = ("nx2androidX", "nx2android", "nx2android-mtk", "nx2androidX-arm", "tools")
ENV_REPO = {"main": "NX2ANDROIDX_DIR", "mtk": "NX2ANDROID_MTK_DIR"}


def _is_repo(p):
    if not p or not p.is_dir():
        return False
    return all((p / m).exists() for m in REPO_MARKERS)


def _rank(name, role):
    """按角色给目录名排序，避免 mtk 角色误命中主仓库（或反之）"""
    n = name.lower()
    if role == "mtk":
        return (0 if "mtk" in n else 1, n)
    return (0 if ("mtk" not in n and ("nx2" in n or "nx2arm" in n)) else 1, n)


def _candidates(role):
    """按优先级生成候选目录，role='main' 或 'mtk'"""
    env = os.environ.get(ENV_REPO[role], "").strip()
    if env:
        yield Path(env).expanduser()

    names = sorted(COMMON_DIRS, key=lambda n: _rank(n, role))
    here = Path.cwd().resolve()
    for base in (here, *here.parents):
        yield base
        for name in names:
            yield base / name

    home = Path.home()
    for rel in ("", "git", "projects", "dev", "repos", "src", "code", "workspace"):
        base = home / rel if rel else home
        for name in names:
            yield base / name

    if os.name == "nt":
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:/")
            if not drive.exists():
                continue
            for name in names:
                yield drive / name
    else:
        for base in (Path("/opt"), Path("/usr/local"), Path("/srv")):
            for name in names:
                yield base / name


def find_repo(role="main"):
    seen = set()
    for p in _candidates(role):
        try:
            key = str(p.resolve()).lower()
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        if _is_repo(p):
            return p.resolve()
    return None


def user_dir():
    if os.environ.get("NX2A_HOME"):
        return Path(os.environ["NX2A_HOME"]).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / "nx2android"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/nx2android"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "nx2android"


def config_path():
    return user_dir() / "config.json"


def read_config():
    try:
        return json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def find_adb():
    for c in (os.environ.get("ADB"), os.environ.get("NX2A_ADB"),
              shutil.which("adb"), read_config().get("adb")):
        if c and Path(c).is_file():
            return Path(c)
    roots = [user_dir() / "toolchains"]
    if os.name == "nt":
        roots.append(Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk")
    else:
        roots += [Path.home() / "Android/Sdk", Path("/opt/android-sdk")]
    for env in ("ANDROID_HOME", "ANDROID_SDK_ROOT"):
        if os.environ.get(env):
            roots.append(Path(os.environ[env]))
    exe = "adb.exe" if os.name == "nt" else "adb"
    for r in roots:
        for p in (r / "platform-tools" / exe, r / "adb"):
            if p.is_file():
                return p.resolve()
    return None


def devices(adb=None):
    adb = adb or find_adb()
    if not adb:
        return []
    try:
        p = subprocess.run([str(adb), "devices", "-l"], capture_output=True,
                           text=True, timeout=20, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return []
    out = []
    for ln in (p.stdout or "").splitlines()[1:]:
        parts = ln.split()
        if len(parts) >= 2 and parts[1] == "device":
            out.append(parts[0])
    return out


def probe():
    main = find_repo("main")
    mtk = find_repo("mtk")
    adb = find_adb()
    cfg = read_config()
    return {
        "REPO": str(main) if main else "",
        "MTK_REPO": str(mtk) if mtk else "",
        "ADB": str(adb) if adb else "",
        "CONFIG": str(config_path()),
        "KEYS": cfg.get("keys", ""),
        "DEVICES": ",".join(devices(adb)),
        "NDK": cfg.get("ndk", ""),
        "DOTNET": cfg.get("dotnet", ""),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--check", action="store_true", help="逐项 ok/missing + 修复提示")
    args = ap.parse_args()
    env = probe()

    if args.json:
        print(json.dumps(env, ensure_ascii=False, indent=2))
        return 0

    if args.check:
        fixes = {
            "REPO": "git clone -b arm https://github.com/zFitness/nx2androidX.git <你想放的目录>",
            "MTK_REPO": "仅 Mali 问题需要：git clone -b master https://github.com/ak48835small/nx2android-mtk.git <目录>",
            "ADB": "python -m porter tools --download  或在仓库根目录运行 porter doctor 看提示",
            "CONFIG": "运行任意 porter 命令后自动生成（config.load 会建目录）",
            "KEYS": "用你自己 Switch 导出的 prod.keys，然后 porter config keys <路径>",
            "DEVICES": "开启设备 USB 调试，数据线连接后 adb devices -l",
            "NDK": "python -m porter tools --download",
            "DOTNET": "python -m porter tools --download（.NET SDK 10）",
        }
        for k, v in env.items():
            mark = "ok     " if v else "missing"
            print(f"{mark} {k:10} {v}")
            if not v:
                print(f"         → {fixes[k]}")
        return 0 if env["REPO"] and env["ADB"] else 1

    for k, v in env.items():
        print(f"{k}={v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
