// The setup assistant can propose role assignments. Only the user can save them.
const modelLabel = (choice) =>
  S.providers[choice.provider].label + (choice.model ? " · " + choice.model : " · default");
const sameModel = (a, b) => a.provider === b.provider && a.model === b.model;
const handoffText = () =>
  S.handoff + "\n\nStudio setup summary\n" + JSON.stringify(S.setupSummary, null, 2);
async function copyPrompt() {
  const text = handoffText();
  try {
    await navigator.clipboard.writeText(text);
    if ($("setupMsg"))
      $("setupMsg").textContent =
        "Copied. Paste the instructions and connection summary into your assistant.";
    else notify("Copied. Paste into your assistant to start setup.");
  } catch {
    if ($("handoffText")) {
      $("handoffText").hidden = false;
      $("handoffText").select();
    } else {
      modal(
        "Give this to your assistant",
        '<p>Copy the prompt and connection summary below.</p><textarea id="handoffText" rows="12" readonly>' +
          esc(text) +
          "</textarea>",
      );
      $("handoffText").select();
    }
  }
}

function openModels() {
  if (!S?.local) return;
  let draftTeam = S.teamId
    ? JSON.parse(JSON.stringify(S.team))
    : { default: null, roles: {}, serial: true, vision: false };
  let choices = [],
    proposed,
    busy = false;
  function register(choice) {
    if (!choices.some((c) => sameModel(c, choice))) choices.push(choice);
  }
  if (draftTeam.default) register(draftTeam.default);
  Object.values(draftTeam.roles).forEach(register);
  const providerOptions = Object.entries(S.providers)
    .map(([name, p]) => '<option value="' + esc(name) + '">' + esc(p.label) + "</option>")
    .join("");
  modal(
    "Models & team",
    `
  <div class="row wrap topline">
    <p>Have a chat assistant already? Give it the setup instructions.</p>
    <button id="copySetup" class="smallButton">Copy setup prompt</button>
    <textarea hidden id="handoffText" rows="7" readonly>${esc(handoffText())}</textarea>
  </div>
  <div class="setupGrid">
    <section>
      <div class="micro green">01　Connect a model</div>
      <div class="card marg">
        <label>Provider<select id="provider">${providerOptions}</select></label>
        <p id="providerHelp"></p>
        <div id="apiKeyBox" hidden>
          <label id="keyPrompt">Session key<input type="password" autocomplete="off" id="sessionKey" placeholder="Stored in server memory only"></label>
          <div class="line wrap"><button id="useKey" class="smallButton">Set session key</button><button hidden id="clearKey" class="smallButton">Forget key</button></div>
        </div>
        <label>Model ID<input id="modelId" placeholder="Type a model ID" autocomplete="off" maxlength="200" spellcheck="false"></label>
        <button class="smallButton" id="catalog">List models</button>
        <div id="pickList" class="marg" hidden></div>
        <div class="line wrap marg"><button id="addModel">Add without test</button><button id="testModel" class="primary">Test & add</button></div>
        <p>Testing sends one short request. Your provider may charge for it. Add as many models as you want to use.</p>
      </div>
      <details class="marg"><summary>Other servers and custom models</summary>
        <p>Copy providers.example.json to providers.local.json and add your API base URL or a trusted command. Restart Studio. See SETUP.md for examples.</p>
      </details>
    </section>
    <section>
      <div class="micro green">02　Build your team</div>
      <label>Default model<select id="defaultChoice"></select></label>
      <div class="card">
        <h3>Ask your first model for help</h3>
        <p id="helpDescription">Start with one working model. Ask it how to connect another or divide the work.</p>
        <label>Help me connect<select id="setupTarget"><option value="">Recommend a next step</option>${providerOptions}</select></label>
        <textarea id="setupQuestion" rows="2" maxlength="600" aria-label="Setup question" placeholder="How can I add a local model for code review?"></textarea>
        <button id="askModel" class="big marg">Get setup guidance ↗</button>
        <p>One call shares your question, tool availability, model IDs and pinned roles with the default model. Leave out keys and private details.</p>
        <div hidden id="stepReply">
          <div id="steps"></div>
          <span class="micro green">Model suggestion</span>
          <p id="answer"></p>
          <button hidden id="openTarget" class="smallButton"></button>
          <div id="suggested" class="marg"></div>
          <button class="big marg" id="preview">Use these assignments</button>
        </div>
      </div>
      <details id="rolePicker" class="marg"><summary id="roleSummary">Assign models by role</summary><p>Explicit role selections stay pinned when you ask for advice. Choose Use default to unpin.</p><div id="roleRows"></div></details>
      <label class="choice"><input id="serial" type="checkbox">Run specialists one at a time to save memory</label>
      <label class="choice"><input id="vision" type="checkbox">Share project screenshots with Playtest</label>
      <p id="summary"></p>
      <button class="big primary" id="saveTeam">Save team</button>
    </section>
  </div>
  <output id="setupMsg" role="status" aria-live="polite"></output>`,
  );
  $("dialog").classList.add("setup");
  const panel = $("form").firstElementChild;
  const currentPanel = () => panel.isConnected && $("dialog").open;
  const status = (msg, type = "tip") => {
    if (!currentPanel()) return;
    $("setupMsg").className = type;
    $("setupMsg").textContent = msg;
  };
  async function work(msg, fn) {
    if (busy) return;
    busy = true;
    status(msg, "busy");
    let controls = [...$("form").querySelectorAll("input,button,select,textarea")].filter(
      (e) => !e.disabled,
    );
    controls.forEach((e) => (e.disabled = true));
    try {
      await fn();
    } catch (e) {
      status(e.message, "warn");
    } finally {
      busy = false;
      controls.forEach((e) => (e.disabled = false));
      if (currentPanel()) updateButtons();
    }
  }
  const formSelection = () => ({ provider: $("provider").value, model: $("modelId").value.trim() });
  function updateButtons() {
    const has = !!draftTeam.default;
    $("saveTeam").disabled = $("askModel").disabled = $("defaultChoice").disabled = !has;
    $("rolePicker").hidden = !has;
    const p = S.providers[$("provider").value];
    $("catalog").disabled = $("testModel").disabled = $("addModel").disabled = !!p.issue;
  }
  function changeProvider() {
    const name = $("provider").value,
      p = S.providers[name];
    $("modelId").value = "";
    $("sessionKey").value = "";
    $("modelId").placeholder = p.listable
      ? "List models or enter an ID"
      : "Blank uses the tool default";
    $("apiKeyBox").hidden = !p.keyEnv;
    $("clearKey").hidden = !p.session;
    $("catalog").hidden = !p.listable;
    $("pickList").hidden = true;
    let tag =
      p.issue ||
      (p.keyEnv
        ? p.session
          ? "Using session key."
          : "Using " + p.keyEnv + "."
        : p.listable
          ? "Check that the server is running."
          : "Command detected. Test to check sign-in.");
    $("providerHelp").textContent = (p.endpoint ? p.endpoint + " · " : "") + tag;
    $("providerHelp").className = p.issue ? "warn" : "";
    updateButtons();
    status("");
  }
  function teamSummary() {
    const overrides = Object.keys(draftTeam.roles);
    $("roleSummary").textContent =
      "Assign models by role" + (overrides.length ? " · " + overrides.length + " overrides" : "");
    $("summary").textContent = draftTeam.default
      ? (overrides.length
          ? "Default and assigned roles will be saved."
          : "All seven roles will use the default model.") + " Changes apply to future missions."
      : "Add your first model to begin.";
  }
  function drawChoices() {
    const options = choices
      .map((c, i) => '<option value="' + i + '">' + esc(modelLabel(c)) + "</option>")
      .join("");
    $("defaultChoice").innerHTML = options || "<option>Add a model first</option>";
    if (draftTeam.default)
      $("defaultChoice").value = choices.findIndex((c) => sameModel(c, draftTeam.default));
    $("roleRows").innerHTML = S.setupSummary.roles
      .map(
        (role, i) =>
          '<label class="role">' +
          esc(role) +
          '<select data-roleidx="' +
          i +
          '"><option value="">Use default</option>' +
          options +
          "</select></label>",
      )
      .join("");
    $("roleRows")
      .querySelectorAll("select")
      .forEach((el) => {
        const role = S.setupSummary.roles[el.dataset.roleidx];
        if (draftTeam.roles[role])
          el.value = choices.findIndex((c) => sameModel(c, draftTeam.roles[role]));
        el.onchange = () => {
          if (el.value === "") delete draftTeam.roles[role];
          else draftTeam.roles[role] = choices[el.value];
          $("stepReply").hidden = true;
          teamSummary();
        };
      });
    $("serial").checked = draftTeam.serial;
    $("vision").checked = draftTeam.vision;
    teamSummary();
    updateButtons();
  }
  $("provider").value = draftTeam.default?.provider || "ollama";
  changeProvider();
  $("modelId").value = draftTeam.default?.model || "";
  drawChoices();
  if (choices.length > 1) $("rolePicker").open = true;
  $("copySetup").onclick = copyPrompt;
  $("provider").onchange = changeProvider;
  $("setupTarget").onchange = () => {
    $("stepReply").hidden = true;
  };
  $("defaultChoice").onchange = () => {
    draftTeam.default = choices[$("defaultChoice").value];
    $("stepReply").hidden = true;
    teamSummary();
  };
  $("serial").onchange = (e) => (draftTeam.serial = e.target.checked);
  $("vision").onchange = (e) => (draftTeam.vision = e.target.checked);
  function keyAction(remove) {
    const provider = $("provider").value,
      value = remove ? "" : $("sessionKey").value.trim(),
      model = $("modelId").value;
    if (!remove && !value) return status("Enter a session key first.", "warn");
    $("sessionKey").value = "";
    work("Updating session…", async () => {
      await request("action", { action: "sessionKey", provider, value });
      await refresh();
      if (!currentPanel()) return;
      changeProvider();
      $("modelId").value = model;
      status(remove ? "Cleared session key." : "Key set until you forget it or the server exits.");
    });
  }
  $("useKey").onclick = () => keyAction(false);
  $("clearKey").onclick = () => keyAction(true);
  $("catalog").onclick = () =>
    work("Looking for models…", async () => {
      let { models } = await request("action", {
        action: "catalog",
        provider: $("provider").value,
      });
      if (!currentPanel()) return;
      $("pickList").innerHTML = models
        .map((m, i) => '<button data-model="' + i + '">' + esc(m) + "</button>")
        .join("");
      $("pickList").hidden = !models.length;
      $("pickList").onclick = (e) => {
        const button = e.target.closest("button");
        if (!button) return;
        $("modelId").value = models[button.dataset.model];
        $("pickList").hidden = true;
        status("Choose a text generation model. Embedding models cannot run a mission.");
      };
      status(
        models.length
          ? "Choose a text model from the list."
          : "No models listed. Load a model or enter its ID.",
      );
    });
  function add(test) {
    const model = formSelection();
    if (S.providers[model.provider].listable && !model.model)
      return status("Choose a model or enter its ID.", "warn");
    work(test ? "Waiting for a text reply…" : "Checking the selection…", async () => {
      await request("action", { action: test ? "testModel" : "checkModel", model });
      if (!currentPanel()) return;
      register(model);
      if (!draftTeam.default) draftTeam.default = model;
      $("stepReply").hidden = true;
      drawChoices();
      $("rolePicker").open = choices.length > 1;
      status(
        (test ? "Received a text reply from " : "Added without testing · ") +
          modelLabel(model) +
          ". " +
          (choices.length > 1
            ? "Assign it to a role or choose it as default."
            : "You can save now or ask for help."),
      );
    });
  }
  $("addModel").onclick = () => add(false);
  $("testModel").onclick = () => add(true);
  $("askModel").onclick = () =>
    work("Asking " + modelLabel(draftTeam.default) + " for setup help…", async () => {
      const requested = $("setupTarget").value;
      const r = await request("action", {
        action: "suggest",
        target: requested,
        pinned: draftTeam.roles,
        model: draftTeam.default,
        candidates: choices.filter((c) => !sameModel(c, draftTeam.default)),
        question: $("setupQuestion").value,
      });
      if (!currentPanel()) return;
      const target = r.target;
      proposed = r.team;
      $("steps").innerHTML = target
        ? '<span class="micro green">Studio instructions · ' +
          esc(S.providers[target].label) +
          "</span><ol>" +
          r.steps.map((step) => "<li>" + esc(step) + "</li>").join("") +
          "</ol>"
        : "";
      $("answer").textContent = r.advice;
      $("openTarget").hidden = !target;
      if (target) {
        $("openTarget").textContent = "Set up " + S.providers[target].label + " ↗";
        $("openTarget").onclick = () => {
          $("provider").value = target;
          changeProvider();
          $("provider").focus();
          $("provider").scrollIntoView({ block: "center" });
        };
      }
      $("stepReply").hidden = false;
      const assignments = Object.entries(proposed.roles);
      $("suggested").textContent = assignments.length
        ? assignments.map(([role, c]) => role + " → " + modelLabel(c)).join(" · ")
        : "Keep the default model for all roles.";
      $("preview").hidden = !assignments.length;
      status("Advice only. Check suggestions before saving.");
      $("stepReply").scrollIntoView({ block: "nearest" });
    });
  $("preview").onclick = () => {
    draftTeam.roles = { ...proposed.roles, ...draftTeam.roles };
    drawChoices();
    $("rolePicker").open = true;
    $("rolePicker").scrollIntoView({ block: "nearest" });
    status("Review the assignments below, then save when ready.");
  };
  $("saveTeam").onclick = () =>
    work("Saving team…", async () => {
      await request("action", { action: "saveTeam", team: draftTeam });
      await refresh();
      if (!currentPanel()) return;
      $("dialog").close();
      if ($("mode").value === "Demo") $("mode").value = "Plan";
      if (current()?.mode === "Demo") {
        active = null;
        selected = "";
      }
      hint();
      render();
      notify("Team saved for future missions.");
    });
}
$("firstModel").onclick = $("models").onclick = openModels;
$("handoff").onclick = copyPrompt;
