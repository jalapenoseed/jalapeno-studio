"""Local orchestration. Model replies are data. Only PC-configured commands may run."""

import importlib.util
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "runs"
DATA.mkdir(exist_ok=True)
TMP = ROOT / "temp"
TMP.mkdir(exist_ok=True)
tempfile.tempdir = str(TMP)
for key in ["TMP", "TEMP", "TMPDIR"]:
    os.environ[key] = str(TMP)
os.environ["PYTHONUTF8"] = "1"
os.environ["NODE_COMPILE_CACHE"] = str(TMP / "node")
TOOLS = {t: shutil.which(t) for t in ("codex", "claude", "agy", "git", "node", "blender")}


def first(pattern):
    return next(
        iter(sorted(Path("C:/Program Files/Blender Foundation").glob(pattern), reverse=True)), None
    )


TOOLS["blender"] = TOOLS["blender"] or first("Blender */blender.exe")
TOOLS["Unreal"] = shutil.which("UnrealEditor-Cmd")
TOOLS["Playwright"] = bool(importlib.util.find_spec("playwright"))


def settings(file):
    path = ROOT / file
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}


projects = settings("projects.json")
if not isinstance(projects, dict) or "General" in projects:
    raise ValueError("projects.json must be an object. General is reserved for file-free plans.")
for name, cfg in projects.items():
    if not isinstance(cfg, dict) or not (cfg.get("repo") or cfg.get("uproject") or "blend" in cfg):
        raise ValueError("Expected a repo, uproject or blend in " + name)
    if cfg.get("edit") and (
        not cfg.get("repo")
        or any(f not in cfg.get("context", []) or not f.endswith(".css") for f in cfg["edit"])
    ):
        raise ValueError("Only CSS files in context may be editable in " + name)
    if any(
        not isinstance(args, list) or not args or not all(isinstance(x, str) for x in args)
        for args in cfg.get("tests", [])
    ):
        raise ValueError("Expected command argument lists for " + name)


def config(j):
    return projects.get(j["project"], {})


def plain(x):
    return "".join(c for c in str(x) if c.isprintable() or c in "\n\t").strip()


def compact(x):
    return json.dumps(x, ensure_ascii=False)


def confined(base, name):
    p = (base / name).resolve()
    if not p.is_relative_to(base.resolve()) or ".git" in [
        x.lower() for x in p.relative_to(base.resolve()).parts
    ]:
        raise ValueError("File outside the project")
    return p


class Stop(Exception):
    pass


class Budget(Exception):
    pass


def kill(p):
    if p.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
    else:
        import signal

        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


# Avoid passing Studio's configured HTTP credentials to project test processes.
provider_keys = set()


def execute(args, cwd, stop, data="", limit=210, provider_env=None):
    env = {k: v for k, v in os.environ.items() if k not in provider_keys}
    if provider_env:
        env.update(provider_env)
    if stop.is_set():
        raise Stop()
    with subprocess.Popen(
        [str(x) for x in args],
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=os.name != "nt",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ) as p:
        deadline = time.monotonic() + limit
        payload = data.encode()
        while True:
            try:
                out, err = p.communicate(payload, timeout=0.45)
                break
            except subprocess.TimeoutExpired:
                payload = None
                if stop.is_set() or time.monotonic() > deadline:
                    kill(p)
                    if stop.is_set():
                        raise Stop()
                    raise RuntimeError(Path(args[0]).name + " timed out")
        if stop.is_set():
            raise Stop()
        return p.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def checked(*args, **kw):
    rc, out, err = execute(*args, **kw)
    if rc:
        raise RuntimeError(plain(err or out)[-350:] or "Command failed")
    return out.strip()


@contextmanager
def session_folder():
    path = tempfile.mkdtemp(prefix="provider-", dir=TMP)
    try:
        yield path
    finally:
        # Windows can hold a provider working directory briefly after exit.
        for delay in [0, 0.3, 1, 2]:
            if delay:
                time.sleep(delay)
            try:
                shutil.rmtree(path)
            except FileNotFoundError:
                break
            except OSError:
                continue
            break


def unpack(s):
    s = s.strip()
    if s.startswith("```"):
        s = s.partition("\n")[2].rsplit("```", 1)[0]
    return json.loads(s)


def inspect_engine(c, stop):
    if "blend" in c:
        if not TOOLS["blender"]:
            raise RuntimeError("Blender not found")
        code = "import bpy,json;print('STUDIO_DATA'+json.dumps(dict(version=bpy.app.version_string,objects=len(bpy.data.objects),materials=len(bpy.data.materials),polygons=sum(len(m.polygons) for m in bpy.data.meshes),missing=[i.name for i in bpy.data.images if i.source=='FILE' and not i.packed_file and not i.has_data][:12])))"
        cmd = [TOOLS["blender"], "--background", "--factory-startup", "--disable-autoexec"]
        if c["blend"]:
            cmd.append(c["blend"])
        val = checked(cmd + ["--python-expr", code], TMP, stop, limit=75)
        return (
            ("Blender file" if c["blend"] else "Blender factory scene • installation check")
            + "\n"
            + next(x[11:] for x in val.splitlines() if x.startswith("STUDIO_DATA"))
        )
    if c.get("uproject"):
        p = Path(c["uproject"])
        meta = json.loads(p.read_text(encoding="utf-8-sig"))
        maps = [str(s.relative_to(p.parent)) for s in (p.parent / "Content").rglob("*.umap")]
        return "Unreal project inventory • editor not launched\n" + compact(
            dict(
                version=meta.get("EngineAssociation"),
                maps=len(maps),
                examples=maps[:6],
                modules=[m["Name"] for m in meta.get("Modules", [])],
            )
        )
    return ""


def screenshot(base, page, filename, stop, width, height):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        extra = {}
        if sys.platform == "win32" and not Path(pw.chromium.executable_path).exists():
            extra["channel"] = "msedge"
        elif (
            sys.platform != "win32"
            and not Path(pw.chromium.executable_path).exists()
            and shutil.which("chromium")
        ):
            extra["executable_path"] = shutil.which("chromium")
        b = pw.chromium.launch(**extra)
        try:
            p = b.new_page(
                viewport={"width": width, "height": height},
                is_mobile=width < 1000,
                has_touch=width < 1000,
                service_workers="block",
            )

            def serve(route):
                url = urlsplit(route.request.url)
                if url.netloc != "studio.invalid" or url.scheme != "https":
                    return route.abort()
                f = confined(base, unquote(url.path).lstrip("/"))
                if not f.is_file() or ".git" in f.parts:
                    return route.fulfill(status=404, body="")
                typ = {".js": "application/javascript", ".css": "text/css"}.get(
                    f.suffix, mimetypes.guess_type(str(f))[0] or "application/octet-stream"
                )
                route.fulfill(path=str(f), content_type=typ)

            p.route("**/*", serve)
            p.route_web_socket("**/*", lambda ws: ws.close())
            errors = []
            p.on("pageerror", lambda e: errors.append(str(e)[:120]))
            p.goto("https://studio.invalid/" + page, wait_until="domcontentloaded", timeout=24000)
            p.wait_for_timeout(1800)
            if stop.is_set():
                raise Stop()
            report = p.evaluate(
                """()=>{let all=[...document.querySelectorAll('button,a,input,select,[role=button]')].map(e=>[e,e.getBoundingClientRect()]).filter(([e,b])=>b.width&&b.height&&b.top<innerHeight&&b.bottom>0&&getComputedStyle(e).visibility!='hidden');return {title:document.title,visibleControls:all.length,canvas:document.querySelectorAll('canvas').length,overflow:document.documentElement.scrollWidth-innerWidth,smallUnder36px:all.filter(([e,b])=>Math.min(b.width,b.height)<36).slice(0,6).map(([e,b])=>(e.id||e.innerText||e.tagName).slice(0,40))}}"""
            )
            report["errors"] = errors[:3]
            p.screenshot(path=str(filename), timeout=12000)
            if not report["visibleControls"] and not report["canvas"]:
                report["errors"].append("No controls or canvas detected")
            return report
        finally:
            b.close()


def verify(c, base, folder, label, stop):
    ok = True
    results = []
    for args in c.get("tests", []):
        rc, out, err = execute(args, base, stop, limit=90)
        results.append(
            ("PASS " if not rc else "FAIL ")
            + " ".join(args)
            + ((": " + plain(err or out)[-260:]) if rc else "")
        )
        ok &= rc == 0
    if c.get("page"):
        sizes = c.get("viewports") or [[390, 844]]
        for index, (width, height) in enumerate(sizes[:6]):
            if stop.is_set():
                raise Stop()
            if not (200 <= width <= 4096 and 200 <= height <= 4096):
                raise ValueError("Choose viewport dimensions from 200 to 4096")
            suffix = "" if index == 0 else "-" + str(index)
            report = screenshot(
                base, c["page"], folder / (label + suffix + ".png"), stop, width, height
            )
            results.append(f"{width} × {height} • " + compact(report))
            ok &= not report["errors"] and report["overflow"] <= 1
    return bool(ok), "\n".join(results) or "No checks configured"


def get_context(c, base, key):
    result = {}
    for name in c.get(key, [])[:5]:
        if name not in c.get("context", []):
            continue
        f = confined(base, name)
        source = f.read_text(encoding="utf-8")
        result[name] = (
            source if len(source) < 8000 else source[:3500] + "\n... omitted ...\n" + source[-4300:]
        )
    return result


def edit(base, c, reply):
    changes = unpack(reply)["changes"]
    if not isinstance(changes, list) or not 1 <= len(changes) <= 5:
        raise ValueError("No applicable changes proposed")
    staged = {}
    for change in changes:
        name = change["file"]
        if name not in c["edit"] or not name.endswith(".css"):
            raise ValueError("Outside stylesheet scope")
        f = confined(base, name)
        if (base / name).absolute() != f:
            raise ValueError("Cannot edit symlink paths")
        t = staged.get(f, f.read_bytes().decode())
        a, b = change["before"], change["after"]
        if not isinstance(a, str) or not isinstance(b, str):
            raise ValueError("Use string replacements")
        if "\r\n" in t:
            a = a.replace("\r\n", "\n").replace("\n", "\r\n")
            b = b.replace("\r\n", "\n").replace("\n", "\r\n")
        if (
            not a.strip()
            or t.count(a) != 1
            or a == b
            or len(b) > 4000
            or re.search(r"url\s*\(|@import|expression\s*\(|\\", b, re.I)
        ):
            raise ValueError("Edit needs unique matching CSS without external resources")
        staged[f] = t.replace(a, b, 1)
    for f, v in staged.items():
        f.write_bytes(v.encode())
