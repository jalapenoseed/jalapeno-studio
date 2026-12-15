import json
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from playwright.sync_api import sync_playwright

base = pathlib.Path(__file__).resolve().parent
with closing(socket.socket()) as sock:
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
out = base / "temp" / "screens"
out.mkdir(exist_ok=True, parents=True)


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, d):
        data = json.dumps(d).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(
            {
                "data": [
                    {"id": "sample-7b"},
                    {"id": "second-4b"},
                    {"id": "high-performance-coder-v2:instruct-q4_K_M"},
                ]
            }
        )

    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        s = d["messages"][0]["content"]
        out = "READY"
        if "setup guide" in s:
            out = json.dumps(
                {
                    "advice": "Add the local model from Models. Test it, then select it for review.",
                    "assignments": {"Review": 1, "Evil": 42},
                }
            )
        self.send({"choices": [{"message": {"content": out}}], "usage": {"total_tokens": 21}})


server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=server.serve_forever, daemon=True).start()
with tempfile.TemporaryDirectory() as temp:
    dest = pathlib.Path(temp)
    for f in base.iterdir():
        if f.is_file() and f.suffix in (".py", ".css", ".html", ".js"):
            shutil.copy(f, dest / f.name)
    (dest / "providers.local.json").write_text(
        json.dumps(
            {
                "sample": {
                    "kind": "chat",
                    "label": "Test local",
                    "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                }
            }
        )
    )
    instance = subprocess.Popen(
        [sys.executable, "studio.py", "--quiet", "--port", str(port)],
        cwd=dest,
        stdout=subprocess.PIPE,
    )
    try:
        print(instance.stdout.readline())
        with sync_playwright() as pw:
            b = pw.chromium.launch(
                **(
                    {"channel": "msedge"}
                    if sys.platform == "win32"
                    and not pathlib.Path(pw.chromium.executable_path).exists()
                    else {}
                )
            )
            for mobile in [False, True]:
                p = b.new_page(
                    viewport=dict(width=390 if mobile else 1430, height=844 if mobile else 1020),
                    is_mobile=mobile,
                    has_touch=mobile,
                )
                p.set_default_timeout(7500)
                errors = []
                p.on("pageerror", lambda e: errors.append(str(e)))
                p.on(
                    "console",
                    lambda m: print("console", m.text[:130]) if m.type == "error" else None,
                )
                p.goto(f"http://127.0.0.1:{port}")
                p.wait_for_selector("#models")

                def screen(name):
                    print(
                        name,
                        p.evaluate("document.documentElement.scrollWidth - innerWidth"),
                        p.evaluate(
                            "document.querySelector('#dialog').scrollWidth-document.querySelector('#dialog').clientWidth"
                        ),
                    )
                    p.screenshot(path=out / f"{name}{int(mobile)}.png")
                    assert p.evaluate("document.documentElement.scrollWidth - innerWidth") <= 1
                    assert (
                        p.evaluate(
                            "document.querySelector('#dialog').scrollWidth-document.querySelector('#dialog').clientWidth"
                        )
                        <= 1
                    )

                screen("home")
                if not mobile:
                    p.context.grant_permissions(["clipboard-read", "clipboard-write"])
                    p.click("#handoff")
                    assert "AGENTS.md" in p.evaluate("navigator.clipboard.readText()")
                p.click("#models")
                screen("setup")
                p.select_option("#provider", "sample")
                p.click("#catalog")
                p.click('[data-model="0"]')
                p.click("#testModel")
                p.wait_for_selector("#askModel:enabled")
                p.fill("#modelId", "second-4b")
                p.click("#addModel")
                p.wait_for_selector("#rolePicker[open]")
                p.select_option("#setupTarget", "ollama")
                p.fill("#setupQuestion", "How do I connect my second model?")
                p.click("#askModel")
                p.wait_for_selector("#preview")
                assert "no API key" in p.inner_text("#steps")
                p.click("#openTarget")
                assert p.input_value("#provider") == "ollama"
                p.click("#preview")
                screen("suggest")
                assert "second-4b" in p.locator('[data-roleidx="4"] option:checked').inner_text()
                p.select_option('[data-roleidx="4"]', "0")
                p.click("#askModel")
                p.wait_for_selector("#preview")
                p.click("#preview")
                assert "sample-7b" in p.locator('[data-roleidx="4"] option:checked').inner_text()
                p.select_option('[data-roleidx="4"]', "1")
                p.click("#saveTeam")
                p.wait_for_selector("#dialog", state="hidden")
                assert p.input_value("#mode") == "Plan"
                p.fill("#goal", "Review keyboard usability")
                p.click("#launch")
                p.click("#yes")
                p.wait_for_selector("#download", timeout=9500)
                assert "Complete" in p.inner_text("#status")
                assert "second-4b" in p.inner_text("#map")
                screen("live")
                if not mobile:
                    p.select_option("#mode", "Demo")
                    p.click("#launch")
                    p.wait_for_selector('#subject:has-text("muted")')
                    p.wait_for_selector('#log:has-text("Scripted")')
                    p.wait_for_selector('#status:has-text("Complete")', timeout=14000)
                    p.click('[data-role="Art direction"]')
                    screen("demo")
                print("errors", errors)
                assert not errors
                p.close()
            b.close()
    finally:
        instance.terminate()
        instance.wait()
server.shutdown()
