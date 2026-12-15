const $ = (x) => document.getElementById(x),
  esc = (x) =>
    String(x ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
const key =
  document.querySelector('meta[name="studio"]').content ||
  location.hash.slice(1) ||
  sessionStorage.getItem("studio");
if (location.hash) {
  sessionStorage.setItem("studio", key);
  history.replaceState(null, "", "/");
}
const names = ["Lead", "Engineering", "Art direction", "Playtest", "Review"],
  tone = ["--lime", "--orange", "--lilac", "--cool", "--lime"];
const icons = [
  "M12 2 2 8l10 6 10-6zM2 12l10 6 10-6M2 16l10 6 10-6",
  "m8 6-6 6 6 6m8-12 6 6-6 6M14 3l-4 18",
  "M12 2Q12 12 2 12Q12 12 12 22Q12 12 22 12Q12 12 12 2ZM4 3v4M2 5h4",
  "M4 18q-2 1-2-2L4 8q1-3 4-2h8q3-1 4 2l2 8q0 4-3 2l-3-3H8zM6 10h4M8 8v4M16 10h.1M18 12h.1",
  "M12 2l9 4v6q-1 6-9 10-8-4-9-10V6zM8 12l3 3 5-6",
];
const hints = [
  "Divides your brief into three assignments and defines success.",
  "Looks for implementation risks and proposes engineering changes.",
  "Designs visual cues and checks the player experience.",
  "Proposes measurable tests and critiques a screenshot when available.",
  "Starts fresh, checks the evidence and resolves disagreements.",
];
const demoGoal = "Make hit and block feedback easy to distinguish during a muted duel on mobile.";
function assigned(j, role) {
  if (j?.mode === "Demo" || (!j && $("mode").value === "Demo")) return "Scripted";
  if (j?.mode === "Checks") return "Local only";
  return (j?.destinations || S.routes)[role] || "Unassigned";
}
let S,
  active,
  selected = "",
  last = "",
  timer,
  options = { limit: 9, tokens: 250000, usd: 3, delay: 0 },
  images = {},
  draft = "";
function notify(s) {
  $("toast").textContent = s;
  $("toast").hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 4300);
}
async function request(path, body) {
  const r = await fetch("/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Studio": key || "", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw Error((await r.json()).error || "Open the current studio link.");
  return path.startsWith("files/") ? r.blob() : r.json();
}
async function act(d) {
  try {
    let r = await request("action", d);
    if (r.id) {
      active = r.id;
      selected = "";
      last = "";
      $("side").classList.remove("show");
    }
    await refresh();
    return true;
  } catch (e) {
    notify(e.message);
    return false;
  }
}
const color = (s) =>
  /Done|Complete|Ready/.test(s)
    ? "done"
    : s == "Running"
      ? "run"
      : /Failed|review|Limit|Flagged|Interrupted/.test(s)
        ? "bad"
        : "";
const dot = (s) => '<i class="dot ' + color(s) + '"></i>';
const current = () => S?.jobs.find((j) => j.id == active);
function setup() {
  $("pair").hidden = !S.local;
  $("project").innerHTML = ["General", ...Object.keys(S.projects)]
    .map((p) => "<option>" + esc(p) + "</option>")
    .join("");
  modes();
  $("mode").value = S.teamId ? "Plan" : "Demo";
  hint();
}
function modes() {
  let p = $("project").value,
    old = $("mode").value;
  let m = [
    "Plan",
    ...(S.local && S.projects[p]
      ? ["Checks", "Audit", ...(S.projects[p].edit.length ? ["Patch", "Bundle"] : [])]
      : []),
    ...(p == "General" ? ["Demo"] : []),
  ];
  $("mode").innerHTML = m
    .map(
      (x) =>
        '<option value="' +
        x +
        '">' +
        {
          Demo: "Offline demo",
          Plan: "Plan",
          Audit: "Live audit",
          Checks: "Local checks",
          Patch: "CSS patch",
          Bundle: "Combine patches",
        }[x] +
        "</option>",
    )
    .join("");
  $("mode").value = m.includes(old) && old != "Demo" ? old : "Plan";
  draft = "";
  $("goal").value = draft;
  hint();
}
function hint() {
  let p = $("project").value,
    m = $("mode").value,
    c = S.projects[p];
  const offline = m == "Demo",
    checks = m == "Checks";
  $("goal").readOnly = offline || checks;
  $("goal").value = offline
    ? demoGoal
    : checks
      ? "Run the configured project checks for " + p + "."
      : draft;
  $("notice").textContent = {
    Demo: "Scripted example. No model calls or project access.",
    Plan: "Sends your brief and project notes to the selected team. No files.",
    Checks: "Runs locally without AI. Git projects use a separate checkout.",
    Audit: "Shares the brief, notes and project inventory or selected code with the team.",
    Patch: "Shares an audit and CSS diff. Edits stay in a separate checkout, with one retry.",
    Bundle: "Combine saved CSS patches in a new checkout. Shares the diff and test results.",
  }[m];
  if (!offline && !checks && !S.teamId)
    $("notice").textContent = S.local
      ? "Connect one model in Models to run a live mission."
      : "Set up Models on your computer first.";
  $("launch").textContent = options.delay
    ? "Queue mission ↗"
    : {
        Demo: "Run demo ↗",
        Plan: "Start plan ↗",
        Checks: "Run checks ↗",
        Audit: "Start audit ↗",
        Patch: "Build patch ↗",
        Bundle: "Combine patches ↗",
      }[m];
}
function modal(t, s) {
  $("dialog").classList.remove("setup");
  $("heading").textContent = t;
  $("form").innerHTML = s;
  $("dialog").showModal();
}
function agent(i, j) {
  const r = names[i],
    step = j?.steps.filter((s) => s.role == r).at(-1);
  return (
    '<button data-role="' +
    r +
    '" class="agent ' +
    (selected == r ? "active" : "") +
    '" style="--tone:var(' +
    tone[i] +
    ')">' +
    dot(step?.status) +
    '<i><svg width="20" height="20" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-linejoin="round" stroke-linecap="round" stroke-width="1.7"><path d="' +
    icons[i] +
    '"/></svg></i><span><b>' +
    r +
    "</b><small>" +
    esc(assigned(j, r)) +
    " · " +
    (step?.status || "Idle") +
    "</small></span></button>"
  );
}
function wire(f) {
  return (
    '<svg class="wire ' +
    (f ? "flip" : "") +
    '" viewBox="0 0 300 36" preserveAspectRatio="none"><path fill="none" stroke="currentColor" d="M150 0V36M48 36V25Q48 18 55 18H245Q252 18 252 25V36"/></svg>'
  );
}
async function img(n, id, target) {
  let path = "files/" + id + "/" + n;
  try {
    if (!images[path]) images[path] = URL.createObjectURL(await request(path));
    target.src = images[path];
    target.onclick = () => modal("Mobile capture", '<img class="big" src="' + images[path] + '">');
  } catch (e) {
    target.alt = "Capture unavailable";
  }
}
function render() {
  const j = current(),
    steps = j?.steps || [],
    running = steps.filter((s) => s.status == "Running");
  $("history").innerHTML =
    S.jobs
      .map(
        (x) =>
          '<button class="job ' +
          (j == x ? "on" : "") +
          '" data-id="' +
          x.id +
          '"><div class="row"><span class="line">' +
          dot(x.status) +
          "<strong>" +
          esc(x.project) +
          "</strong></span><small>" +
          esc(x.mode) +
          "</small></div><div>" +
          esc(x.goal) +
          "</div></button>",
      )
      .join("") || '<p class="sub title">No missions yet</p>';
  $("count").textContent = S.jobs.length;
  $("pause").textContent = S.paused ? "Resume queue" : "Pause queue";
  $("models").hidden = !S.local;
  $("welcome").hidden = !S.local || !!S.teamId;
  $("tags").textContent = S.teamId
    ? [...new Set(Object.values(S.routes))].join("  /  ")
    : "No model connected";
  $("tags").title = $("tags").textContent;
  $("stop").hidden = !j || !["Running", "Queued"].includes(j.status);
  $("team").textContent = j ? j.project + " / " + j.mode : "Agent hierarchy";
  $("subject").textContent = j ? j.goal : "Select a role to see its assignment.";
  $("status").innerHTML = dot(j?.status) + " " + (j?.status || "Standby");
  $("map").innerHTML =
    agent(0, j) +
    wire(false) +
    '<div class="trio">' +
    [1, 2, 3].map((i) => agent(i, j)).join("") +
    "</div>" +
    wire(true) +
    agent(4, j);
  const step = selected
    ? steps.filter((x) => x.role == selected).at(-1)
    : running[0] || steps.at(-1);
  let title = selected || (j?.report ? "Mission report" : step?.role || "How the team works");
  let copy = selected
    ? step?.body || hints[names.indexOf(selected)]
    : j?.report ||
      step?.body ||
      (running.length
        ? "Waiting for " + running.map((x) => x.provider).join(", ") + "…"
        : j?.status == "Queued"
          ? "Scheduled for " + new Date(j.due * 1000).toLocaleString()
          : "One lead splits the brief. Three specialists tackle it. A fresh reviewer checks their answers.\n\nSelect any role to inspect its work, or run the offline demo above.");
  let shot = !selected && steps.filter((x) => x.image).at(-1)?.image;
  $("detail").innerHTML =
    '<div class="row"><span class="micro green">' +
    (selected
      ? esc(assigned(j, selected))
      : j?.mode == "Demo"
        ? "Scripted example"
        : j?.mode == "Checks"
          ? "Local only"
          : "Mission brief") +
    "</span>" +
    (selected ? '<button class="plain" id="back">Back ↗</button>' : "") +
    "</div><h2>" +
    esc(title) +
    '</h2><div class="copy">' +
    esc(copy).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>") +
    (shot ? '<img class="shot" id="shot" alt="Mobile capture">' : "") +
    "</div>";
  if (shot) img(shot, j.id, $("shot"));
  if (selected)
    $("back").onclick = () => {
      selected = "";
      render();
    };
  $("stats").innerHTML = j
    ? "<span>" +
      j.calls +
      " / " +
      j.limit +
      " calls</span><span>" +
      j.tokens.toLocaleString() +
      " reported tokens</span>" +
      (j.cost
        ? "<span>$" + j.cost.toFixed(3) + " reported cost</span>"
        : "<span>Cost unavailable</span>") +
      (j.rev ? "<span>Git " + esc(j.rev) + "</span>" : "")
    : "";
  $("download").hidden = !j?.end;
  $("patch").hidden = !j?.patch;
  let open = [...document.querySelectorAll("details[open]")].map((d) => d.id);
  $("log").innerHTML =
    (j?.worktree
      ? '<p class="sub" style="overflow-wrap:anywhere;margin-bottom:10px">' +
        esc(j.worktree) +
        "</p>"
      : "") +
    steps
      .map(
        (s, i) =>
          '<details class="entry" id="s' +
          i +
          '" ' +
          (open.includes("s" + i) ? "open" : "") +
          '><summary><span class="row"><span class="line">' +
          dot(s.status) +
          esc(s.role) +
          " <small>" +
          esc(s.provider) +
          "</small></span><small>" +
          esc(s.status) +
          "　" +
          (s.end ? Math.round(s.end - s.start) + "s" : "") +
          "</small></span></summary><p>" +
          esc(s.body || "Working…") +
          "</p></details>",
      )
      .reverse()
      .join("");
  if (!steps.length)
    $("log").innerHTML = '<span class="sub">Assignments and results will appear here.</span>';
}
async function refresh() {
  try {
    let data = await request("state"),
      first = !S;
    S = data;
    $("online").className = "dot done";
    $("host").textContent = S.local ? "Local studio" : "Phone connected";
    $("pair").textContent = S.phone ? "Phone link · on" : "Pair phone";
    if (first) {
      active = S.jobs[0]?.id;
      setup();
    }
    let fingerprint = JSON.stringify([
      active,
      S.teamId,
      S.paused,
      S.jobs.map((x) => [x.id, x.status, x.steps.map((s) => s.status)]),
    ]);
    if (fingerprint != last) {
      last = fingerprint;
      render();
    }
  } catch (e) {
    $("host").textContent = "Disconnected";
    $("online").className = "dot bad";
    if (!S)
      $("notice").textContent = "Unable to connect. Open the link printed by the running studio.";
  }
}
$("mode").onchange = () => {
  hint();
  render();
};
$("project").onchange = () => {
  modes();
  render();
};
$("goal").oninput = () => (draft = $("goal").value);
$("menu").onclick = () => $("side").classList.add("show");
$("closeSide").onclick = () => $("side").classList.remove("show");
$("history").onclick = (e) => {
  let x = e.target.closest("[data-id]");
  if (x) {
    active = x.dataset.id;
    selected = "";
    $("side").classList.remove("show");
    render();
  }
};
$("map").onclick = (e) => {
  let x = e.target.closest("[data-role]");
  if (x) {
    selected = x.dataset.role;
    render();
    if (innerWidth < 821) $("detail").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
};
$("new").onclick = () => {
  active = null;
  selected = "";
  $("side").classList.remove("show");
  $("mode").value = "Plan";
  draft = "";
  hint();
  render();
  $("goal").focus();
  window.scrollTo(0, 0);
};
$("close").onclick = () => $("dialog").close();
$("pause").onclick = () => act({ action: "pause", paused: !S.paused });
$("stop").onclick = () => act({ action: "stop", id: active });
$("launch").onclick = async () => {
  if (!S) return;
  const d = {
    action: "queue",
    teamId: S.teamId,
    project: $("project").value,
    mode: $("mode").value,
    goal: $("goal").value,
    ...options,
  };
  if (!["Demo", "Checks"].includes(d.mode) && !S.teamId)
    return S.local ? openModels() : notify("Configure Models on your computer first.");
  if (!d.goal.trim()) return notify("Enter a mission first.");
  let send = async () => {
    $("launch").disabled = true;
    $("dialog").close();
    if (await act(d)) {
      options.delay = 0;
      $("budget").textContent = "Limits & schedule";
      hint();
      notify(S.paused ? "Queued while paused" : "Mission queued");
    }
    $("launch").disabled = false;
  };
  if (["Demo", "Checks"].includes(d.mode)) return send();
  const c = S.projects[d.project];
  const bundle = d.mode === "Bundle";
  const sources = bundle
    ? S.jobs.filter((j) => j.project === d.project && j.mode === "Patch" && j.end && j.patch)
    : [];
  if (bundle && !sources.length) return notify("Build a patch for this project first.");
  const namesUsed = Object.keys(S.routes).filter(
    (role) => d.mode === "Patch" || !["Patch", "Correction"].includes(role),
  );
  const routes = [...new Set(namesUsed.map((role) => S.routes[role]))];
  const images = d.mode !== "Plan" && S.team.vision;
  modal(
    "Launch " + d.mode.toLowerCase() + "?",
    "<p>" +
      esc(d.goal) +
      "</p><p>" +
      esc($("notice").textContent) +
      "</p>" +
      (d.mode != "Plan" && c?.context.length
        ? "<p>Shared excerpts · " + esc(c.context.join(", ")) + "</p>"
        : "") +
      (d.mode == "Patch" ? "<p>Editable copies · " + esc(c.edit.join(", ")) + "</p>" : "") +
      (bundle
        ? "<p>Choose up to four previous patches.</p>" +
          sources
            .map(
              (j) =>
                '<label class="line"><input style="width:18px" type="checkbox" name="source" value="' +
                j.id +
                '">' +
                esc(j.goal) +
                "</label>",
            )
            .join("")
        : "") +
      '<p class="green">' +
      routes.map(esc).join("<br>") +
      "</p>" +
      (images
        ? "<p>First screenshot, if available, goes to " + esc(S.routes.Playtest) + ".</p>"
        : "") +
      "<p>Up to " +
      d.limit +
      ' calls using your accounts. Cost limits only count provider-reported dollar amounts. No automatic billing cap. Keep secrets out of your brief.</p><button class="big primary" id="yes">Launch mission ↗</button>',
  );
  $("yes").onclick = () => {
    if (bundle)
      d.sources = [...document.querySelectorAll("[name=source]:checked")].map((v) => v.value);
    send();
  };
};
$("memory").onclick = () => {
  let p = $("project").value;
  modal(
    esc(p) + " memory",
    "<p>" +
      esc(S.projects[p]?.memory) +
      '</p><p>These notes are included in this project’s future live briefs.</p><textarea rows="7" maxlength="2000" id="notes" ' +
      (!S.local ? "readonly" : "") +
      ">" +
      esc(S.notes[p]) +
      "</textarea>" +
      (S.local ? '<button class="primary big" id="save">Save notes</button>' : ""),
  );
  if (S.local)
    $("save").onclick = async () => {
      if (await act({ action: "notes", project: p, text: $("notes").value })) $("dialog").close();
    };
};
$("limits").onclick = () => {
  modal(
    "Limits & schedule",
    Object.keys(options)
      .map(
        (k, i) =>
          "<label>" +
          [
            "Maximum calls per mission (1–9)",
            "Reported tokens",
            "Provider-reported USD only",
            "Start delay in minutes (0–10080)",
          ][i] +
          '<input type="number" id="o' +
          k +
          '" min="' +
          [1, 1, 0.01, 0][i] +
          '" max="' +
          [9, 2000000, 100, 10080][i] +
          '" step="' +
          [1, 1, 0.01, 1][i] +
          '" required value="' +
          options[k] +
          '"></label>',
      )
      .join("") +
      '<p>Plans use 5 calls. Patches use up to 8. Calls already running can exceed token and cost thresholds. Keep this PC awake with the studio running.</p><button class="primary big" id="save">Apply</button>',
  );
  $("save").onclick = () => {
    for (let k of Object.keys(options)) if (!$("o" + k).reportValidity()) return;
    for (let k of Object.keys(options)) options[k] = Number($("o" + k).value);
    $("budget").textContent = options.delay ? "In " + options.delay + " min" : "Limits & schedule";
    hint();
    $("dialog").close();
  };
};
$("systems").onclick = () =>
  modal(
    "Local tools",
    "<p>Detection checks installations. Test a model in Models to check access.</p>" +
      Object.entries(S.tools)
        .map(
          ([k, v]) =>
            '<p class="row">' +
            esc(k) +
            '<span class="line">' +
            dot(v ? "Done" : "Failed") +
            (v ? "Detected" : "Missing") +
            "</span></p>",
        )
        .join("") +
      "<p>Pause holds future missions. Use Stop on a mission to interrupt active calls.</p>",
  );
async function download(n) {
  try {
    const b = await request("files/" + active + "/" + n),
      a = document.createElement("a");
    a.href = URL.createObjectURL(b);
    a.download = active + "-" + n;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  } catch (e) {
    notify(e.message);
  }
}
$("download").onclick = () => download("report.md");
$("patch").onclick = () => download("changes.patch");
async function pairing() {
  try {
    const r = await request("action", { action: "pair" });
    modal(
      "Scan with your phone",
      "<p>Use the same trusted Wi-Fi. Treat this code as private. Expires at " +
        new Date(r.until * 1000).toLocaleTimeString() +
        '.</p><canvas id="qr" style="display:block;width:78%;margin:16px auto;image-rendering:pixelated"></canvas><p style="overflow-wrap:anywhere">' +
        esc(r.url) +
        '</p><button class="big" id="off">Disconnect phone access</button>',
    );
    $("off").onclick = async () => {
      if (await act({ action: "disconnect" })) $("dialog").close();
    };
    drawCode($("qr"), r.url);
  } catch (e) {
    notify(e.message);
  }
}
$("pair").onclick = () => {
  if (S.phone) return pairing();
  modal(
    "Pair phone",
    '<p>Enable access for one hour on a trusted private network. This uses local HTTP without encryption. Anyone with the link can read runs and notes, start plans using your accounts, and manage the queue. Project file actions stay on the PC.</p><p>No public tunnel or firewall changes are made.</p><button class="big primary" id="connect">Enable for one hour</button>',
  );
  $("connect").onclick = pairing;
};
refresh();
setInterval(refresh, 1700);
