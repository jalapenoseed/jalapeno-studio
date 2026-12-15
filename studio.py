"""Mission queue, isolated project checks and the local dashboard."""

import argparse
import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
import uuid
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import providers
import studio_setup
from engine import (
    DATA,
    ROOT,
    TOOLS,
    Budget,
    Stop,
    checked,
    compact,
    config,
    edit,
    execute,
    get_context,
    inspect_engine,
    plain,
    projects,
    verify,
)

lock = threading.RLock()
setup_gate = threading.Lock()
team = studio_setup.current_team()
LIVE = ("Plan", "Audit", "Patch", "Bundle")
events = {}
db = DATA / "queue.json"
state = (
    json.loads(db.read_text(encoding="utf-8"))
    if db.exists()
    else dict(jobs=[], notes={}, paused=False)
)


def save():
    with lock:
        tmp = db.with_suffix(".tmp")
        tmp.write_text(compact(state), encoding="utf-8")
        os.replace(tmp, db)


def update(job, **data):
    with lock:
        job.update(data)
        save()


def append(j, role, provider, status, body=""):
    with lock:
        step = dict(role=role, provider=provider, status=status, body=body, start=time.time())
        j["steps"].append(step)
        save()
        return step


def finish(step, body, status="Done"):
    update(step, body=body, status=status, end=time.time())


demoGoal = "Make hit and block feedback easy to distinguish during a muted duel on mobile."
demo = {
    "Lead": "Split the duel into three checks. Engineering owns confirmation timing. Art owns sound-off cues. QA owns the two-phone test.",
    "Engineering": "Show the press immediately. Wait for the authoritative event before displaying an outcome. Ignore repeated event IDs.",
    "Art direction": "A hollow shield reads as a block. A short gold burst reads as a hit. Keep both above the opponent and clear of the thumb.",
    "Playtest": "Simulate late and duplicate updates. On two muted phones, watch ten alternating outcomes. Both players should see the same ten cues exactly once.",
    "Review": "Keep the tap animation immediate and reserve the shield or burst for a confirmed result. First inspect whether events already have unique IDs. Pass when two muted clients agree on all ten outcomes under lag. This is an example, no gameplay test ran.",
}
roles = ["Engineering", "Art direction", "Playtest"]


def call(j, role, prompt, stop, pic=None):
    choice = providers.route(j["team"], role) if "team" in j else None
    offline = j["mode"] == "Demo"
    with lock:
        if stop.is_set():
            raise Stop()
        if not offline:
            if j["calls"] >= j["limit"] or j["tokens"] >= j["tokenLimit"] or j["cost"] >= j["usd"]:
                raise Budget("Usage threshold reached before " + role)
            j["calls"] += 1
        step = append(j, role, providers.display(choice) if choice else "Scripted", "Running")
    try:
        if offline:
            if stop.wait(1.65):
                raise Stop()
            val, n, cost = demo[role], 0, 0
        else:
            val, n, cost = providers.generate(choice, prompt, stop, pic)
        with lock:
            j["tokens"] += n
            j["cost"] = round(j["cost"] + cost, 6)
            step["tokens"] = n
            finish(step, val)
        return val
    except Exception as exc:
        finish(step, str(exc)[:450], "Stopped" if isinstance(exc, Stop) else "Failed")
        raise


def evidence(j, folder, stop, base, c, label):
    step = append(j, "Local checks", "Local", "Running")
    try:
        passed, report = verify(c, base, folder, label, stop)
        if (folder / (label + ".png")).exists():
            step["image"] = label + ".png"
        finish(step, report, "Done" if passed else "Flagged")
        return passed, report
    except Exception as e:
        finish(step, str(e), "Failed")
        raise


def save_patch(base, c, folder, stop):
    rc, diff, _ = execute(["git", "diff", "--no-ext-diff", "--", *c["edit"]], base, stop)
    if rc or not diff:
        raise ValueError("No changes to save")
    (folder / "changes.patch").write_bytes(diff.encode())
    return diff


def run(j, stop):
    mode = j["mode"]
    offline = mode == "Demo"
    if mode in LIVE:
        if not j.get("team") or providers.signature(j["team"]) != j.get("signature"):
            raise ValueError("Provider configuration changed. Review and submit a new mission.")
        providers.team_config(j["team"])
    folder = DATA / j["id"]
    folder.mkdir(exist_ok=True)
    c = config(j)
    brief = {
        "goal": j["goal"],
        "project": j["project"],
        "constraints": c.get("memory", ""),
        "notes": j["notes"],
    }
    pic = None
    base = folder / "checkout"
    if mode in ["Audit", "Patch", "Checks", "Bundle"]:
        if c.get("repo"):
            repo = Path(c["repo"])
            rev = checked(["git", "rev-parse", "HEAD"], repo, stop)
            checked(["git", "worktree", "add", "--detach", base, rev], repo, stop, limit=120)
            update(j, rev=rev[:9], worktree=str(base))
            if mode == "Bundle":
                for src in j["sources"]:
                    source = DATA / src
                    if checked(["git", "rev-parse", "HEAD"], source / "checkout", stop) != rev:
                        raise ValueError("Patch source uses a different revision")
                    checked(["git", "apply", "--", source / "changes.patch"], base, stop)
                diff = save_patch(base, c, folder, stop)
                update(j, patch=True)
                brief["candidate diff"] = diff[:5800]
            ok, report = evidence(j, folder, stop, base, c, "before")
            if j.get("team", {}).get("vision") and (folder / "before.png").exists():
                pic = folder / "before.png"
            brief["baseline"] = report
            if mode == "Checks":
                return ("Complete" if ok else "Needs review", report)
            brief["excerpts"] = get_context(c, base, "context")
        else:
            summary = inspect_engine(c, stop)
            append(j, "Inventory", "Local", "Done", summary)
            if mode == "Checks":
                return "Complete", summary
            brief["inventory"] = summary
    headline = {k: v for k, v in brief.items() if k != "excerpts"}
    lead = call(
        j,
        "Lead",
        "Lead a software and design team. Assign one distinct task each to Engineering, Art direction and Playtest. Define success. 90 words maximum.\n"
        + compact(headline),
        stop,
    )
    if not offline and j["limit"] - j["calls"] < 3:
        raise Budget("Need three calls for parallel work")

    def worker(role):
        view = brief if role == "Engineering" else headline
        extra = (
            "Critique visible mobile issues in the attached image as well as the check report."
            if pic and role == "Playtest"
            else ""
        )
        return call(
            j,
            role,
            "You own "
            + role
            + ". "
            + extra
            + " Answer only your part with concrete recommendations and a test in under 120 words. Separate evidence and assumptions.\n"
            + compact([view, lead]),
            stop,
            pic if role == "Playtest" else None,
        )

    replies = {}
    with ThreadPoolExecutor(1 if j.get("team", {}).get("serial") else 3) as pool:
        futures = {pool.submit(worker, r): r for r in roles}
        for future in as_completed(futures):
            replies[futures[future]] = future.result()
    results = [headline, lead, replies]
    if mode != "Patch":
        verdict = call(
            j,
            "Review",
            "You are a fresh independent reviewer. Resolve disagreements. Give one decision, a next action and a measurable test in under 160 words. Flag missing evidence.\n"
            + compact(results),
            stop,
        )
        if mode == "Bundle":
            return "Needs review", report + "\n\n" + verdict
        return "Complete", verdict
    reason = ""
    for attempt in range(2):
        if stop.is_set():
            raise Stop()
        task = 'Propose a minimal mobile CSS change matching the goal. Return ONLY JSON {"changes":[{"file":"exact provided path","before":"exact unique substring","after":"replacement"}]}. Max 5 edits. No URLs, imports or omissions. Include only changes within editable files. No markdown.\n'
        answer = call(
            j,
            "Correction" if attempt else "Patch",
            task
            + compact([results, {"editable": get_context(c, base, "edit"), "feedback": reason}]),
            stop,
        )
        if stop.is_set():
            raise Stop()
        try:
            edit(base, c, answer)
        except (KeyError, TypeError, ValueError) as e:
            reason = str(e) + ("\n" + reason if reason else "")
            append(j, "Validation", "Local", "Flagged", reason)
            continue
        diff = save_patch(base, c, folder, stop)
        update(j, patch=True)
        ok, report = evidence(j, folder, stop, base, c, "after" + str(attempt))
        verdict = call(
            j,
            "Review",
            "Review this CSS diff and test output independently against the brief. Start with PASS or REVISE, then state issues and a measurable manual check in under 140 words. Avoid guessing unseen visuals.\n"
            + compact([headline, diff[:12000], report]),
            stop,
        )
        if ok and diff and re.match(r"^PASS\b", verdict.upper().lstrip("*# _")):
            return "Ready for review", verdict
        reason = verdict + "\n" + report
    return "Needs review", reason


def worker_loop():
    while True:
        time.sleep(0.35)
        with lock:
            if state["paused"]:
                continue
            j = next(
                (
                    x
                    for x in reversed(state["jobs"])
                    if x["status"] == "Queued" and x["due"] <= time.time()
                ),
                None,
            )
            if not j:
                continue
            stop = events[j["id"]] = threading.Event()
            update(j, status="Running", start=time.time())
        try:
            status, report = run(j, stop)
        except Stop:
            status, report = "Stopped", "Cancelled. Any existing checkout remains separate."
        except Budget as e:
            status, report = "Limit reached", str(e)
        except Exception as e:
            status, report = "Failed", plain(e)[:650] or type(e).__name__
        with lock:
            events.pop(j["id"], None)
            for s in j["steps"]:
                if s["status"] == "Running":
                    s["status"] = "Stopped"
            update(j, status=status, report=report, end=time.time())
            folder = DATA / j["id"]
            folder.mkdir(exist_ok=True)
            (folder / "report.md").write_text(
                "# "
                + j["project"]
                + " • "
                + j["mode"]
                + "\n\n"
                + j["goal"]
                + "\n\n## "
                + status
                + "\n\n"
                + report
                + "\n\n"
                + "\n\n".join(
                    "## " + s["role"] + " • " + s["provider"] + "\n\n" + s["body"]
                    for s in j["steps"]
                ),
                encoding="utf-8",
            )


def enqueue(d):
    project = d.get("project", "General")
    mode = d.get("mode", "Demo")
    if mode == "Demo":
        project = "General"
    if project not in [*projects, "General"]:
        raise ValueError("Unknown project")
    c = projects.get(project, {})
    if mode == "Bundle":
        refs = d.get("sources", [])
        valid = {
            j["id"]
            for j in state["jobs"]
            if j["mode"] == "Patch" and j["project"] == project and j.get("patch") and j.get("end")
        }
        if (
            not isinstance(refs, list)
            or not 1 <= len(refs) <= 4
            or not all(isinstance(x, str) and x in valid for x in refs)
        ):
            raise ValueError("Select one to four completed patches from this project")
    if (
        mode not in ["Demo", "Plan", "Checks", "Audit", "Patch", "Bundle"]
        or (mode in ["Audit", "Checks"] and not c)
        or (mode in ["Patch", "Bundle"] and not c.get("edit"))
    ):
        raise ValueError("Unsupported mode")
    goal = demoGoal if mode == "Demo" else plain(d.get("goal", ""))
    if not goal or len(goal) > 3000:
        raise ValueError("Add a goal up to 3000 characters")
    if len([j for j in state["jobs"] if j["status"] == "Queued"]) >= 20:
        raise ValueError("Queue full")

    def num(name, default, low, high):
        x = float(d.get(name, default))
        if not low <= x <= high:
            raise ValueError("Check " + name)
        return x

    if mode in LIVE:
        snapshot = providers.team_config(team)
        if d.get("teamId") and d["teamId"] != providers.signature(snapshot):
            raise ValueError("Team changed. Refresh and review destinations before starting.")
        if num("limit", 9, 1, 9) < (6 if mode == "Patch" else 5):
            raise ValueError("Increase call limit to cover a full run")
    job = dict(
        id=uuid.uuid4().hex[:12],
        project=project,
        mode=mode,
        goal=goal,
        notes=state["notes"].get(project, ""),
        status="Queued",
        created=time.time(),
        due=time.time() + 60 * num("delay", 0, 0, 10080),
        steps=[],
        calls=0,
        tokens=0,
        cost=0,
        limit=int(num("limit", 9, 1, 9)),
        tokenLimit=int(num("tokens", 250000, 1, 2000000)),
        usd=num("usd", 3, 0.01, 100),
    )
    if mode in LIVE:
        job.update(
            team=snapshot,
            signature=providers.signature(snapshot),
            destinations={
                r: providers.display(providers.route(snapshot, r)) for r in providers.ROLES
            },
        )
    if mode == "Bundle":
        job["sources"] = refs
    state["jobs"].insert(0, job)
    save()
    return job["id"]


def handle(d, local):
    global team
    action = d.get("action")
    if action in ("catalog", "sessionKey", "saveTeam", "testModel", "checkModel", "suggest"):
        if not local:
            raise ValueError("Manage models on the host computer.")
        if not setup_gate.acquire(blocking=False):
            raise ValueError("A setup request is already running.")
        try:
            if action == "catalog":
                return dict(models=providers.list_models(d["provider"]))
            if action == "sessionKey":
                providers.set_session_key(d["provider"], d["value"])
                return {}
            if action == "checkModel":
                return providers.selection(d["model"])
            if action == "testModel":
                return studio_setup.test_connection(d["model"])
            if action == "suggest":
                return studio_setup.suggest(
                    d["model"],
                    d.get("candidates", []),
                    d.get("question", ""),
                    d.get("target", ""),
                    d.get("pinned", {}),
                )
            with lock:
                team = studio_setup.save_team(d["team"])
                return dict(team=team)
        finally:
            setup_gate.release()
    with lock:
        a = d["action"]
        if a == "pair" and local:
            return enable_phone()
        if a == "disconnect" and local:
            disable_phone()
            return {}
        if a == "queue":
            if not local and d["mode"] not in ["Demo", "Plan"]:
                raise ValueError("Use the PC for project access")
            return dict(id=enqueue(d))
        if a == "pause":
            state["paused"] = bool(d["paused"])
        elif a == "notes" and local and d["project"] in [*projects, "General"]:
            state["notes"][d["project"]] = plain(d["text"])[:2000]
        elif a == "stop":
            j = next(x for x in state["jobs"] if x["id"] == d["id"])
            if j["status"] == "Queued":
                j["status"] = "Stopped"
            elif j["id"] in events:
                events[j["id"]].set()
        else:
            raise ValueError("Unsupported action")
        save()
        return {}


key = secrets.token_urlsafe(32)
hosts = set()
phoneHost = ""
phoneKey = ""
phoneUntil = 0
lan = None


def disable_phone():
    global lan, phoneKey, phoneHost, phoneUntil
    current = lan
    phoneKey = ""
    phoneUntil = 0
    hosts.discard(phoneHost)
    phoneHost = ""
    lan = None
    if current:
        current.shutdown()
        current.server_close()


def enable_phone():
    global lan, phoneHost, phoneKey, phoneUntil
    with lock:
        if not lan:
            nets = [
                ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")
            ]
            ips = [
                x
                for x in socket.gethostbyname_ex(socket.gethostname())[2]
                if any(ipaddress.ip_address(x) in n for n in nets)
            ]
            if not ips:
                raise ValueError("Connect the PC to a private network first.")
            ip = sorted(ips, key=lambda x: not x.startswith("192.168."))[0]
            lan = ThreadingHTTPServer((ip, port), Handler)
            phoneHost = ip + ":" + str(port)
            phoneKey = secrets.token_urlsafe(32)
            phoneUntil = time.time() + 3600
            hosts.add(phoneHost)
            threading.Thread(target=lan.serve_forever, daemon=True).start()

            def expire(k):
                with lock:
                    if k == phoneKey:
                        disable_phone()

            t = threading.Timer(3600, expire, [phoneKey])
            t.daemon = True
            t.start()
        return {"url": "http://" + phoneHost + "/#" + phoneKey, "until": phoneUntil}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, data, status=200, typ="application/json"):
        b = data if isinstance(data, bytes) else compact(data).encode()
        self.send_response(status)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' blob: data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        )
        self.end_headers()
        self.wfile.write(b)

    def allowed(self):
        self.local = self.client_address[0] == "127.0.0.1" and self.server is not lan
        host = self.headers.get("Host", "")
        return (
            host in hosts
            and (self.local or host == phoneHost)
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def auth(self):
        if not self.allowed():
            return False
        if not self.local and (not phoneKey or time.time() >= phoneUntil):
            return False
        return secrets.compare_digest(
            self.headers.get("X-Studio", "").encode(), (key if self.local else phoneKey).encode()
        )

    def do_GET(self):
        if not self.allowed():
            return self.send({}, 403)
        if self.path in ("/qr.js", "/app.js", "/setup.js", "/studio.css"):
            mime = "text/css" if self.path.endswith(".css") else "application/javascript"
            return self.send((ROOT / self.path[1:]).read_bytes(), 200, mime + "; charset=utf-8")
        if self.path == "/":
            page = (
                (ROOT / "index.html")
                .read_text(encoding="utf-8-sig")
                .replace("LOCAL_KEY_HERE", key if self.local else "")
            )
            return self.send(page.encode(), 200, "text/html; charset=utf-8")
        if not self.auth():
            return self.send({}, 403)
        if self.path == "/state":
            with lock:
                info = dict(
                    **state,
                    phone=bool(lan),
                    local=self.local,
                    tools={k: bool(v) for k, v in TOOLS.items()},
                    projects={
                        k: dict(
                            edit=v.get("edit", []),
                            memory=v.get("memory", ""),
                            context=v.get("context", []),
                        )
                        for k, v in projects.items()
                    },
                    team=team,
                    teamId=providers.signature(team) if team else "",
                    routes={r: providers.display(providers.route(team, r)) for r in providers.ROLES}
                    if team
                    else {},
                )
                if self.local:
                    info.update(
                        providers=providers.inventory(),
                        setupSummary=studio_setup.summary(),
                        handoff=studio_setup.HELPER_PROMPT,
                    )
                payload = compact(info).encode()
            return self.send(payload)
        if re.fullmatch(
            r"/files/[a-f0-9]{12}/(before.png|after[01].png|report.md|changes.patch)", self.path
        ):
            _, _, i, n = self.path.split("/")
            if n in ("before.png", "after0.png", "after1.png", "report.md", "changes.patch"):
                p = DATA / i / n
                if p.is_file():
                    return self.send(
                        p.read_bytes(),
                        200,
                        "image/png" if n.endswith(".png") else "text/plain; charset=utf-8",
                    )
        self.send({}, 404)

    def do_POST(self):
        if self.path != "/action" or not self.auth():
            return self.send({}, 403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n < 24000:
                raise ValueError("Request too large")
            body = json.loads(self.rfile.read(n))
            if not isinstance(body, dict):
                raise ValueError("Expected a request object")
            self.send(handle(body, self.local))
        except Exception as e:
            self.send(dict(error=providers.redact(str(e))[:260]), 400)


def main():
    global phoneHost, port
    ap = argparse.ArgumentParser()
    ap.add_argument("--phone", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--port", type=int, default=8734)
    ns = ap.parse_args()
    port = ns.port
    host = "127.0.0.1:" + str(port)
    hosts.add(host)
    phoneHost = ""
    url = "http://" + host + "/"
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print("Port in use. Check the running studio at " + url)
        return
    if ns.phone:
        print("Private LAN link", enable_phone()["url"])
    for j in state["jobs"]:
        if j["status"] == "Running":
            j.update(status="Interrupted", report="Server restarted. Inspect before resubmitting.")
            for step in j["steps"]:
                if step["status"] == "Running":
                    step["status"] = "Interrupted"
    save()
    print("Studio open at " + url, flush=True)
    threading.Thread(target=worker_loop, daemon=True).start()
    if not ns.quiet:
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    main()
