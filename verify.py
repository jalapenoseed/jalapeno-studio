"""Offline integration tests, disposable Git fixture and fake providers."""

import json
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp).resolve()
    for name in [
        "engine.py",
        "studio.py",
        "providers.py",
        "studio_setup.py",
        "index.html",
        "qr.js",
        "app.js",
        "setup.js",
        "studio.css",
    ]:
        shutil.copyfile(Path(__file__).with_name(name), p / name)
    sys.path.insert(0, str(p))
    import studio as s

    repo = p / "fixture"
    repo.mkdir()
    for args in (
        ["init", "-q"],
        ["config", "user.name", "Test"],
        ["config", "user.email", "test@example.invalid"],
    ):
        subprocess.run(["git", *args], cwd=repo, check=True)
    (repo / "ui.css").write_text("button{height:22px}")
    subprocess.run(["git", "add", "ui.css"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "fixture"], cwd=repo, check=True)
    import providers as models
    from studio_setup import suggest

    def invalid(fn, *args):
        try:
            fn(*args)
        except ValueError:
            return
        raise AssertionError("Expected rejection")

    invalid(s.enqueue, dict(mode="Plan", goal="no model yet"))
    assert s.enqueue(dict(mode="Demo"))
    default = dict(provider="ollama", model="sample:7b")
    other = dict(provider="lmstudio", model="review")
    basic = {"default": default}
    s.handle(dict(action="saveTeam", team=basic), True)
    assert s.studio_setup.current_team() == s.team
    for action in ["catalog", "testModel", "checkModel", "saveTeam", "sessionKey", "suggest"]:
        invalid(s.handle, dict(action=action), False)
    invalid(models.team_config, dict(default=default, command=["echo"]))
    invalid(
        models.team_config,
        dict(default=dict(provider="ollama", model="sample", base_url="https://example.invalid")),
    )
    invalid(models.team_config, dict(default=dict(provider="ollama", model="")))
    invalid(models.team_config, dict(default=dict(provider="not-real", model="anything")))
    invalid(
        models.add_profiles,
        dict(bad=dict(kind="chat", label="Not allowed", base_url="http://example.com/v1")),
    )
    invalid(
        models.add_profiles,
        dict(
            bad=dict(
                kind="chat",
                label="No credentials",
                base_url="https://user:example@example.invalid/v1",
            )
        ),
    )
    invalid(
        models.add_profiles,
        dict(bad=dict(kind="chat", label="Query", base_url="https://example.com/v1?key=abc")),
    )
    invalid(
        models.add_profiles,
        dict(
            bad=dict(kind="chat", label="Inline", base_url="https://example.com/v1", key="literal")
        ),
    )
    invalid(models.model_id, "sk-fixture")
    original = (p / "team.local.json").read_bytes()
    canary = "fictional-secret-for-setup-test"
    models.set_session_key("openai", canary)
    response = json.dumps(
        dict(
            advice="Check the second model",
            assignments={"Review": 1, "Lead": True, "Patch": 100, "Extra": 1},
            command=["never"],
        )
    )
    with patch.object(s.studio_setup, "generate", return_value=(response, 4, 0)) as fake_helper:
        result = suggest(default, [other], "How do I add a reviewer?", "openai")
        assert result["team"]["roles"] == {"Review": other}
        assert result["team"]["default"] == default
        assert fake_helper.call_count == 1
        sent = fake_helper.call_args.args[1]
        assert (
            "OPENAI_API_KEY" in sent
            and canary not in sent
            and "http://" not in sent
            and str(p) not in sent
        )
        assert (p / "team.local.json").read_bytes() == original
        invalid(suggest, default, [], canary)
    with patch.object(s.studio_setup, "generate", return_value=("Choose a model", 0, 0)):
        assert suggest(default, [])["team"]["roles"] == {}
    wrong = json.dumps({"advice": "Get a key", "assignments": {"Review": 0, "Engineering": 1}})
    with patch.object(s.studio_setup, "generate", return_value=(wrong, 0, 0)):
        fixed = suggest(default, [other], "Review", "ollama", {"Review": other})
        assert fixed["team"]["roles"] == {"Review": other}
        assert "no API key" in fixed["steps"][0] and "Get a key" not in fixed["advice"]
        invalid(suggest, default, [], "", "ollama", {"Review": other})
    print("PASS  Pinned roles and local credential instructions")
    print("PASS  Model settings, first-run assistant, untrusted suggestions and host-only setup")
    models.add_profiles(
        {
            "runner": dict(
                kind="command",
                label="Test CLI",
                command=[
                    sys.executable,
                    "-c",
                    "import os,sys;print(os.getenv('STUDIO_MODEL')+' '+sys.stdin.read()[-6:])",
                ],
            )
        }
    )
    assert (
        models.generate(dict(provider="runner", model="tiny"), "prompt", threading.Event())[0]
        == "tiny prompt"
    )
    assert models.cli_result("claude", '{"result":"ok","total_cost_usd":0.2}') == ("ok", 0, 0.2)
    assert (
        models.cli_result(
            "agy", '{"event":"result","result":{"status":"SUCCESS","response":"ok"}}'
        )[0]
        == "ok"
    )
    assert models.cli_result(
        "codex",
        '{"type":"item.completed","item":{"type":"agent_message","text":"ok"}}\n{"type":"turn.completed","usage":{"input_tokens":5}}',
    ) == ("ok", 5, 0)
    print("PASS  CLI fixtures and custom stdin adapter")
    (p / "fake.png").write_bytes(b"png")
    protocols = {
        "ollama": (
            "/api/chat",
            {"message": {"content": "ok"}, "prompt_eval_count": 4, "eval_count": 3},
        ),
        "chat": (
            "/chat/completions",
            {"choices": [{"message": {"content": "ok"}}], "usage": {"total_tokens": 7}},
        ),
        "responses": (
            "/responses",
            {
                "output": [{"type": "message", "content": [{"text": "ok"}]}],
                "usage": {"total_tokens": 7},
            },
        ),
        "anthropic": (
            "/messages",
            {
                "content": [{"type": "text", "text": "ok"}],
                "usage": {"input_tokens": 5, "output_tokens": 2},
            },
        ),
        "gemini": (
            "/models/sample:generateContent",
            {
                "candidates": [{"content": {"parts": [{"text": "ok"}]}}],
                "usageMetadata": {"totalTokenCount": 7},
            },
        ),
    }
    for kind, (path, reply) in protocols.items():
        suffix, body = models.request_body(kind, "sample", "hello", p / "fake.png")
        assert path == suffix and "cG5n" in json.dumps(body) and "hello" in json.dumps(body)
        assert models.parse_result(kind, reply) == ("ok", 7, 0)

    class Endpoint(s.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"data":[{"id":"sample"}]}')

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert self.headers["Authorization"] == "Bearer " + canary
            assert body["model"] == "sample" and self.path == "/v1/chat/completions"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(protocols["chat"][1]).encode())

    stub = s.ThreadingHTTPServer(("127.0.0.1", 0), Endpoint)
    threading.Thread(target=stub.serve_forever, daemon=True).start()
    models.add_profiles(
        {
            "stub": dict(
                kind="chat",
                label="Fixture",
                key_env="STUDIO_TEST_KEY",
                base_url=f"http://127.0.0.1:{stub.server_port}/v1",
            )
        }
    )
    models.set_session_key("stub", canary)
    assert models.list_models("stub") == ["sample"]
    assert (
        s.studio_setup.test_connection(dict(provider="stub", model="sample"))["reportedTokens"] == 7
    )
    stub.shutdown()
    stub.server_close()
    print("PASS  Five HTTP formats, image inputs, catalog, credentials and local HTTP round trip")
    s.projects["Example"] = dict(
        repo=str(repo),
        context=["ui.css"],
        edit=["ui.css"],
        tests=[[sys.executable, "-c", 'print("test")']],
    )

    def fake(tool, prompt, stop, picture):
        if "Propose a minimal" in prompt:
            if "try again" not in prompt:
                return "{}", 7, 0
            return (
                json.dumps(dict(changes=[dict(file="ui.css", before="22px", after="44px")])),
                7,
                0,
            )
        return "PASS", 7, 0.001

    real = s.edit

    def edit(*args):
        if args[-1] == "{}":
            raise ValueError("try again")
        real(*args)

    s.edit = edit
    models.generate = fake
    s.handle(dict(action="saveTeam", team=result["team"]), True)
    s.enqueue(dict(mode="Plan", goal="Mixed models"))
    plan = s.state["jobs"][0]
    s.handle(dict(action="saveTeam", team=basic), True)
    assert s.run(plan, threading.Event())[0] == "Complete"
    assert plan["calls"] == 5 and plan["steps"][-1]["provider"] == "LM Studio · review"
    assert plan["steps"][0]["provider"] == "Ollama · sample:7b"
    invalid(s.enqueue, dict(mode="Plan", goal="old team", teamId="old"))
    plan["signature"] = "changed"
    invalid(s.run, plan, threading.Event())
    print("PASS  Mixed routing and queued team snapshots")
    s.enqueue(dict(project="Example", mode="Patch", goal="Bigger buttons"))
    j = s.state["jobs"][0]
    a, b = s.run(j, threading.Event())
    assert a == "Ready for review", (a, b)
    assert "22px" in (repo / "ui.css").read_text()
    assert "44px" in (Path(j["worktree"]) / "ui.css").read_text()
    assert j["patch"] and j["calls"] == 7
    assert (s.DATA / j["id"] / "changes.patch").exists()
    j["end"] = time.time()
    s.enqueue(dict(project="Example", mode="Bundle", sources=[j["id"]], goal="Check candidate"))
    bundle = s.state["jobs"][0]
    assert s.run(bundle, threading.Event())[0] == "Needs review"
    assert "44px" in (Path(bundle["worktree"]) / "ui.css").read_text()
    try:
        real(
            repo,
            s.projects["Example"],
            json.dumps({"changes": [{"file": "../ui.css", "before": "22", "after": "44"}]}),
        )
        raise AssertionError
    except ValueError:
        pass
    s.enqueue(dict(mode="Plan", tokens=1, goal="budget"))
    try:
        s.run(s.state["jobs"][0], threading.Event())
        raise AssertionError
    except s.Budget:
        pass
    try:
        s.handle(dict(action="queue", mode="Audit", goal="no"), False)
        raise AssertionError
    except ValueError:
        pass
    print("PASS  Isolated Git patch, retry, limits, path restriction and phone permissions")
    server = s.ThreadingHTTPServer(("127.0.0.1", 0), s.Handler)
    s.port = server.server_port
    host = "127.0.0.1:" + str(s.port)
    s.hosts.add(host)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = "http://" + host
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def fetch(path, **headers):
        return opener.open(urllib.request.Request(url + path, headers=headers), timeout=5).read()

    for headers in [
        {},
        {"Host": "evil.invalid"},
        {"X-Studio": s.key, "Origin": "https://example.org"},
    ]:
        try:
            fetch("/state", **headers)
            raise AssertionError
        except urllib.error.HTTPError as ex:
            assert ex.code == 403
    assert s.key.encode() in fetch("/")
    assert json.loads(fetch("/state", **{"X-Studio": s.key}))["local"]
    assert len(fetch("/qr.js")) > 27000 and len(fetch("/setup.js")) > 4000
    assert canary.encode() not in fetch("/state", **{"X-Studio": s.key})
    assert (
        canary.encode() not in s.db.read_bytes()
        and canary.encode() not in (p / "team.local.json").read_bytes()
    )
    with (
        patch.object(s.socket, "gethostbyname_ex", return_value=("pc", [], ["192.168.1.210"])),
        patch.object(s, "ThreadingHTTPServer") as listener,
    ):
        r = s.handle({"action": "pair"}, True)
        assert "#" + s.phoneKey in r["url"] and s.phoneKey != s.key
        s.handle({"action": "disconnect"}, True)
        assert not s.phoneKey and s.lan is None
    for job in (j, bundle):
        subprocess.run(
            ["git", "worktree", "remove", "--force", job["worktree"]], cwd=repo, check=True
        )
    server.shutdown()
    server.server_close()
    print("PASS  Host, origin, API credentials and temporary phone pairing")
