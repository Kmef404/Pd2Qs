import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .config import APP_NAME, APP_VERSION, BUILD_SHA, CFG

OWNER = "Kmef404"
REPO = "Pd2Qs"
UA = "%s/%s (+https://github.com/%s/%s)" % (APP_NAME, APP_VERSION, OWNER, REPO)
PROJECT_URL = "https://github.com/%s/%s" % (OWNER, REPO)


class UpdateError(Exception):
    pass


def api_root():
    base = (CFG.get("update_api") or "").strip() or "https://api.github.com"
    return base.rstrip("/")


def repo_api():
    return "%s/repos/%s/%s" % (api_root(), OWNER, REPO)


def _request(url, accept="application/vnd.github+json"):
    return Request(url, headers={"User-Agent": UA, "Accept": accept})


def _json(url, timeout=12):
    with urlopen(_request(url), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def version_tuple(text):
    s = re.sub(r"^[vV]", "", str(text or "").strip())
    nums = [int(x) for x in re.split(r"[^0-9]+", s) if x.isdigit()][:4]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def is_newer(remote, local):
    return version_tuple(remote) > version_tuple(local)


def _pick_asset(assets):
    best = None
    for a in assets or []:
        name = str(a.get("name") or "").lower()
        if name.endswith(".exe"):
            return a
        if name.endswith(".zip") and best is None and "model" not in name:
            best = a
    return best


def _blank():
    return {
        "kind": "latest",
        "version": APP_VERSION,
        "notes": "",
        "asset": None,
        "url": PROJECT_URL,
    }


def check():
    info = _blank()
    try:
        data = _json(repo_api() + "/releases/latest")
    except HTTPError as e:
        if e.code == 404:
            return _check_commits(info)
        raise UpdateError("检查更新失败（HTTP %s）" % e.code)
    except URLError as e:
        raise UpdateError("连不上 GitHub：%s" % getattr(e, "reason", e))
    except Exception as e:
        raise UpdateError("检查更新失败：%s" % e)
    tag = str(data.get("tag_name") or data.get("name") or "").strip()
    notes = str(data.get("body") or "").strip()
    info["notes"] = notes
    info["url"] = str(data.get("html_url") or PROJECT_URL)
    if tag and is_newer(tag, APP_VERSION):
        info["kind"] = "release"
        info["version"] = re.sub(r"^[vV]", "", tag)
        info["asset"] = _pick_asset(data.get("assets"))
        return info
    info["version"] = re.sub(r"^[vV]", "", tag) or APP_VERSION
    return info


def _check_commits(info):
    if str(BUILD_SHA) == "dev":
        return info
    try:
        data = _json(repo_api() + "/commits?per_page=1")
    except (HTTPError, URLError, Exception):
        return info
    if not isinstance(data, list) or not data:
        return info
    sha = str(data[0].get("sha") or "")[:7]
    commit = data[0].get("commit") or {}
    msg = str(commit.get("message") or "").strip()
    if sha and sha.lower() != str(BUILD_SHA).lower()[:7]:
        info["kind"] = "source"
        info["version"] = sha
        info["notes"] = msg
        info["url"] = "%s/commit/%s" % (PROJECT_URL, data[0].get("sha") or sha)
    return info


def _asset_sources(asset):
    out = []
    for key in ("url", "browser_download_url"):
        u = str(asset.get(key) or "").strip()
        if u and u not in out:
            out.append(u)
    return out


def download(asset, dest_dir, progress, stopped=None):
    urls = _asset_sources(asset)
    if not urls:
        raise UpdateError("更新包里没有下载地址")
    name = str(asset.get("name") or "update.exe")
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    part = dest_dir / (name + ".part")
    total = int(asset.get("size") or 0)
    last_err = None
    for url in urls:
        for attempt in range(4):
            got = part.stat().st_size if part.exists() else 0
            if total and got >= total:
                break
            headers = {
                "User-Agent": UA,
                "Accept": "application/octet-stream",
                "Cache-Control": "no-cache",
            }
            if got > 0:
                headers["Range"] = "bytes=%d-" % got
            try:
                req = Request(url, headers=headers)
                with urlopen(req, timeout=45) as r:
                    status = int(getattr(r, "status", 200) or 200)
                    if got > 0 and status != 206:
                        got = 0
                        part.unlink(missing_ok=True)
                    if not total:
                        total = int(r.headers.get("Content-Length") or 0) + got
                    mode = "ab" if got else "wb"
                    with open(part, mode) as f:
                        while True:
                            if stopped is not None and stopped():
                                raise UpdateError("已取消下载")
                            chunk = r.read(262144)
                            if not chunk:
                                break
                            f.write(chunk)
                            got += len(chunk)
                            progress(got, total)
                if total and got >= total:
                    break
            except UpdateError:
                raise
            except HTTPError as e:
                last_err = "HTTP %s" % e.code
            except URLError as e:
                last_err = str(getattr(e, "reason", e))
            except Exception as e:
                last_err = str(e)
            if attempt < 3:
                time.sleep(1.5 * (attempt + 1))
        if total and part.exists() and part.stat().st_size >= total:
            break
    have = part.stat().st_size if part.exists() else 0
    if total and have < total:
        part.unlink(missing_ok=True)
        raise UpdateError("下载失败：%s" % (last_err or "连接被中断"))
    if have <= 0:
        raise UpdateError("下载失败：%s" % (last_err or "没有收到任何数据"))
    part.replace(dest)
    return dest


def prepare_exe(path):
    path = Path(path)
    if path.suffix.lower() != ".zip":
        return path
    out = path.parent / "unpacked"
    if out.exists():
        for p in out.rglob("*"):
            if p.is_file():
                p.unlink(missing_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        z.extractall(out)
    best = None
    for p in out.rglob("*.exe"):
        if best is None or p.stat().st_size > best.stat().st_size:
            best = p
    if best is None:
        raise UpdateError("压缩包里没有找到 exe")
    return best


def can_self_update():
    return os.name == "nt" and bool(getattr(sys, "frozen", False))


def launch_updater(new_exe, tray_restart=True):
    if not can_self_update():
        raise UpdateError("源码运行模式不支持自替换")
    target = Path(sys.executable)
    new_exe = Path(new_exe)
    tmp = Path(tempfile.gettempdir()) / "Pd2QShot_update"
    tmp.mkdir(parents=True, exist_ok=True)
    script = tmp / "apply_update.ps1"
    args = "'--tray'" if tray_restart else "''"
    body = (
        "$ErrorActionPreference = 'SilentlyContinue'\r\n"
        "$target = '%s'\r\n"
        "$source = '%s'\r\n"
        "for ($i = 0; $i -lt 120; $i++) {\r\n"
        "    if (Test-Path -LiteralPath $source) {\r\n"
        "        Copy-Item -LiteralPath $source -Destination $target -Force -ErrorAction SilentlyContinue\r\n"
        "        if ($?) { break }\r\n"
        "    }\r\n"
        "    Start-Sleep -Milliseconds 800\r\n"
        "}\r\n"
        "Start-Sleep -Milliseconds 600\r\n"
        "Start-Process -FilePath $target -ArgumentList %s\r\n"
        "Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue\r\n"
    ) % (target, new_exe, args)
    script.write_text(body, encoding="utf-8-sig")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", str(script)],
        creationflags=flags,
        close_fds=True,
    )
    return True
