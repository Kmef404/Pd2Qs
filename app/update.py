import json
import os
import re
import shutil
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


def _dl_note(msg):
    try:
        p = Path(tempfile.gettempdir()) / "Pd2QShot_update" / "dl.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists() and p.stat().st_size > 65536:
            p.unlink()
        with open(p, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
    except Exception:
        pass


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
    progress(0, total)
    _dl_note("begin total=%d urls=%d" % (total, len(urls)))
    fails = 0
    rounds = 0
    while fails < 10 and rounds < 200:
        rounds += 1
        got = part.stat().st_size if part.exists() else 0
        if total and got >= total:
            break
        moved = 0
        for url in urls:
            headers = {
                "User-Agent": UA,
                "Accept": "application/octet-stream",
                "Cache-Control": "no-cache",
            }
            if got > 0:
                headers["Range"] = "bytes=%d-" % got
            try:
                req = Request(url, headers=headers)
                with urlopen(req, timeout=15) as r:
                    status = int(getattr(r, "status", 200) or 200)
                    if got > 0 and status != 206:
                        got = 0
                        moved = 0
                        part.unlink(missing_ok=True)
                    if not total:
                        total = int(r.headers.get("Content-Length") or 0) + got
                    mode = "ab" if got else "wb"
                    _dl_note("open %s status=%d from=%d" % (url.split("?")[0][-40:], status, got))
                    progress(got, total)
                    stall_at = time.time()
                    stall_bytes = got
                    with open(part, mode) as f:
                        while True:
                            if stopped is not None and stopped():
                                raise UpdateError("已取消下载")
                            chunk = r.read(262144)
                            if not chunk:
                                break
                            f.write(chunk)
                            got += len(chunk)
                            moved += len(chunk)
                            progress(got, total)
                            if time.time() - stall_at > 20:
                                if got - stall_bytes < 262144:
                                    _dl_note("stalled at %d" % got)
                                    last_err = "连接停滞，正在续传"
                                    break
                                stall_at = time.time()
                                stall_bytes = got
                if total and got >= total:
                    break
                last_err = last_err or "连接提前结束"
                _dl_note("stream end got=%d moved=%d" % (got, moved))
            except UpdateError:
                raise
            except HTTPError as e:
                last_err = "HTTP %s" % e.code
                _dl_note("http %s on %s" % (e.code, url.split("?")[0][-30:]))
            except URLError as e:
                last_err = str(getattr(e, "reason", e))
                _dl_note("urlerr %s" % last_err)
            except Exception as e:
                last_err = str(e)
                _dl_note("err %s: %s" % (type(e).__name__, e))
            if total and part.exists() and part.stat().st_size >= total:
                break
            if stopped is not None and stopped():
                raise UpdateError("已取消下载")
            time.sleep(0.4)
        if total and part.exists() and part.stat().st_size >= total:
            break
        if moved > 0:
            fails = 0
        else:
            fails += 1
            time.sleep(min(1.6, 0.4 * fails))
    have = part.stat().st_size if part.exists() else 0
    if total and have < total:
        _dl_note("give up have=%d total=%d err=%s" % (have, total, last_err))
        raise UpdateError("下载失败：%s" % (last_err or "连接被中断"))
    if have <= 0:
        _dl_note("give up empty err=%s" % last_err)
        raise UpdateError("下载失败：%s" % (last_err or "没有收到任何数据"))
    _dl_note("done size=%d" % have)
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


def update_dir():
    if getattr(sys, "frozen", False):
        cand = Path(sys.executable).parent / ".update"
        try:
            cand.mkdir(parents=True, exist_ok=True)
            probe = cand / "w.tmp"
            probe.write_bytes(b"0")
            probe.unlink()
            return cand
        except Exception:
            pass
    tmp = Path(tempfile.gettempdir()) / "Pd2QShot_update"
    tmp.mkdir(parents=True, exist_ok=True)
    return tmp


def cleanup_mei(max_age=300):
    base = Path(tempfile.gettempdir())
    cur = os.path.normcase(str(getattr(sys, "_MEIPASS", "")))
    try:
        entries = [d for d in base.glob("_MEI*") if d.is_dir()]
    except Exception:
        return 0
    removed = 0
    now = time.time()
    for d in entries:
        try:
            if cur and os.path.normcase(str(d)) == cur:
                continue
            if now - d.stat().st_mtime < max_age:
                continue
            trash = d.with_name(d.name + ".__del")
            if trash.exists():
                shutil.rmtree(str(trash), ignore_errors=True)
            d.rename(trash)
            shutil.rmtree(str(trash), ignore_errors=True)
            removed += 1
        except Exception:
            pass
    return removed


def cleanup_old():
    target = Path(sys.executable)
    old = target.parent / (target.name + ".old")
    if old.exists():
        try:
            old.unlink()
        except Exception:
            pass


def read_result():
    for p in (update_dir() / "apply.result",
              Path(tempfile.gettempdir()) / "Pd2QShot_update" / "apply.result"):
        if not p.exists():
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="ignore").strip()
            p.unlink()
        except Exception:
            return ""
        return text
    return ""


def launch_updater(new_exe, tray_restart=True):
    if not can_self_update():
        raise UpdateError("源码运行模式不支持自替换")
    target = Path(sys.executable)
    new_exe = Path(new_exe)
    tmp = update_dir()
    log = tmp / "apply.log"
    result = tmp / "apply.result"
    script = tmp / "apply_update.ps1"
    arg = "--tray" if tray_restart else ""
    body = UPDATER_TEMPLATE
    body = body.replace("@SCRIPT@", str(script))
    body = body.replace("@LOG@", str(log))
    body = body.replace("@RESULT@", str(result))
    body = body.replace("@TARGET@", str(target))
    body = body.replace("@SOURCE@", str(new_exe))
    body = body.replace("@ARGS@", arg)
    body = body.replace("@PID@", str(os.getpid()))
    script.write_text(body, encoding="utf-8-sig")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    env = dict(os.environ)
    for k in list(env):
        if k.startswith("_PYI_") or k.upper() == "_MEIPASS2":
            env.pop(k, None)
    subprocess.Popen(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", str(script)],
        creationflags=flags,
        close_fds=True,
        env=env,
    )
    return True


UPDATER_TEMPLATE = r"""$ErrorActionPreference = 'SilentlyContinue'
foreach ($ev in @('_PYI_APPLICATION_HOME_DIR','_PYI_PARENT_PROCESS_LEVEL','_PYI_ARCHIVE_FILE','_PYI_SPLASH_IPC','_MEIPASS2')) {
    Remove-Item -LiteralPath ('Env:' + $ev) -ErrorAction SilentlyContinue
}
$log = '@LOG@'
$result = '@RESULT@'
$target = '@TARGET@'
$source = '@SOURCE@'
$old = $target + '.old'
$runargs = '@ARGS@'
$oldpid = @PID@
function Note($m) {
    $line = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss') + ' ' + $m
    Add-Content -LiteralPath $log -Value $line -Encoding utf8
}
function Finish($state, $msg) {
    Note $msg
    Set-Content -LiteralPath $result -Value ($state + ' ' + $msg) -Encoding utf8
}
Note 'updater begin'
$n = 0
while ($n -lt 120) {
    $alive = $false
    try {
        $p = Get-Process -Id $oldpid -ErrorAction Stop
        if (-not $p.HasExited) { $alive = $true }
    } catch {
        $alive = $false
    }
    if (-not $alive) { break }
    Start-Sleep -Milliseconds 250
    $n = $n + 1
}
Note ('old process exited after ' + $n + ' ticks')
Start-Sleep -Milliseconds 400
$ok = $false
$i = 0
while ($i -lt 60) {
    $i = $i + 1
    try {
        if (Test-Path -LiteralPath $old) {
            Remove-Item -LiteralPath $old -Force -ErrorAction Stop
        }
        [IO.File]::Move($target, $old)
    } catch {
        Note ('rename failed ' + $i + ' : ' + $_.Exception.Message)
        Start-Sleep -Milliseconds 400
        if (-not (Test-Path -LiteralPath $target)) {
            if (Test-Path -LiteralPath $old) {
                try { [IO.File]::Move($old, $target) } catch { Note 'restore failed' }
            }
        }
        continue
    }
    try {
        [IO.File]::Move($source, $target)
        $ok = $true
        break
    } catch {
        Note ('move failed ' + $i + ' : ' + $_.Exception.Message)
        try { [IO.File]::Move($old, $target) } catch { Note 'restore after move failed' }
    }
    Start-Sleep -Milliseconds 400
}
if (-not $ok) {
    Finish 'FAIL' 'replace failed, old file kept'
    if (Test-Path -LiteralPath $target) {
        if ($runargs -eq '') {
            Start-Process -FilePath $target
        } else {
            Start-Process -FilePath $target -ArgumentList $runargs
        }
    }
    Remove-Item -LiteralPath $PSCommandPath -Force
    exit 1
}
Note 'replace ok'
try {
    if (Test-Path -LiteralPath $old) {
        Remove-Item -LiteralPath $old -Force -ErrorAction Stop
    }
} catch {
    Note 'old file still locked, will retry on next start'
}
$sd = 0
try {
    Get-ChildItem -LiteralPath $env:TEMP -Directory -Filter '_MEI*' -ErrorAction SilentlyContinue | ForEach-Object {
        try {
            if (((Get-Date) - $_.LastWriteTime).TotalSeconds -lt 300) {
                return
            }
            $trash = $_.FullName + '.__del'
            if (Test-Path -LiteralPath $trash) {
                Remove-Item -LiteralPath $trash -Recurse -Force -ErrorAction SilentlyContinue
            }
            Rename-Item -LiteralPath $_.FullName -NewName ($_.Name + '.__del') -ErrorAction Stop
            Remove-Item -LiteralPath $trash -Recurse -Force -ErrorAction SilentlyContinue
            $sd = $sd + 1
        } catch {
        }
    }
} catch {
}
Note ('cleared stale runtime dirs ' + $sd)
$sp = Split-Path -Path $source -Parent
if ($sp -and (Test-Path -LiteralPath $sp)) {
    try {
        Get-ChildItem -LiteralPath $sp -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
    } catch {
    }
}
Finish 'OK' 'update applied'
$launched = $false
$k = 0
$cwd = Split-Path -Path $target -Parent
$pname = [IO.Path]::GetFileNameWithoutExtension($target)
while ($k -lt 3) {
    $k = $k + 1
    try {
        if ($runargs -eq '') {
            $np = Start-Process -FilePath $target -WorkingDirectory $cwd -PassThru -ErrorAction Stop
        } else {
            $np = Start-Process -FilePath $target -ArgumentList $runargs -WorkingDirectory $cwd -PassThru -ErrorAction Stop
        }
        $waited = 0
        while ($waited -lt 45) {
            Start-Sleep -Seconds 3
            $waited = $waited + 3
            $w = @(Get-Process -Name $pname -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -ne '' })
            if ($w.Count -gt 0) {
                $launched = $true
                break
            }
        }
        if ($launched) {
            break
        }
        Note ('relaunch try ' + $k + ' no window in ' + $waited + 's')
    } catch {
        Note ('relaunch try ' + $k + ' failed ' + $_.Exception.Message)
    }
    Start-Sleep -Milliseconds 800
}
if ($launched) {
    Note 'relaunched'
} else {
    Finish 'FAIL' 'update applied but relaunch failed'
}
Remove-Item -LiteralPath $PSCommandPath -Force
exit 0
"""

