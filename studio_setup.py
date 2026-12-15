"""Safe setup entry point for people, a chat assistant or an agent with a terminal."""

import argparse
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path

from engine import ROOT, compact, settings, unpack
from providers import (
    ROLES,
    display,
    generate,
    inventory,
    list_models,
    redact,
    selection,
    team_config,
)

TEAM_FILE = ROOT / "team.local.json"
HELPER_PROMPT = """Help me set up Jalapeño Seed Studio using the models I already have.
Read AGENTS.md and SETUP.md from https://github.com/jalapenoseed/jalapeno-studio.
For the full walkthrough read https://raw.githubusercontent.com/jalapenoseed/jalapeno-studio/main/SETUP.md.
If you have a terminal, run python studio_setup.py inspect in the repository.
Otherwise ask me to paste the setup summary from Models. Never ask for a key or a .env file.
Start with one working text model. Ask which other models I want to connect, which should stay local,
and whether cloud calls are OK. Walk me through each missing connection, one at a time.
Show me the proposed team and data destinations before saving. Never run a paid test without my OK."""


def current_team():
    data = settings(TEAM_FILE.name)
    return team_config(data, check=False) if data else {}


def save_team(raw):
    team = team_config(raw)
    with tempfile.NamedTemporaryFile(
        "w", dir=ROOT, prefix=".team-", suffix=".tmp", encoding="utf-8", delete=False
    ) as f:
        json.dump(team, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        os.replace(f.name, TEAM_FILE)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return team


def summary():
    """The only profile metadata the setup model sees. No secrets, paths, endpoints or commands."""
    result = {}
    for name, p in inventory().items():
        if p["listable"]:
            status = "key missing" if p["issue"] else "unverified API"
        else:
            status = "executable missing" if p["issue"] else "executable found, login unverified"
        result[name] = dict(kind=p["kind"], status=status)
    return {"providers": result, "roles": list(ROLES)}


def test_connection(choice):
    selected = selection(choice)
    _, tokens, _ = generate(selected, "Reply with only the word READY.", threading.Event())
    return dict(receivedText=True, provider=display(selected), reportedTokens=tokens)


def connection_steps(name):
    """Host-authored instructions. No provider reply controls connection details."""
    p = inventory()[name]
    if name == "ollama":
        start = (
            "Start Ollama with a local text model. The built-in local connection needs no API key."
        )
    elif name == "lmstudio":
        start = "Load a text model and start the local server in LM Studio. This preset uses no API key."
    elif p["keyEnv"]:
        start = (
            "Set a private session key on the host or use " + p["keyEnv"] + " before startup."
            if p["issue"]
            else "A credential is available. Test access before relying on it."
        )
    elif p["listable"]:
        start = "Start the server for your local profile and check its configured base URL."
    elif p["kind"] == "command":
        start = (
            p["issue"] or "Check that the configured command reads stdin and prints a text reply."
        )
    else:
        start = p["issue"] or "Verify the CLI sign-in on the host computer."
    choose = (
        "Choose List models or enter a text model ID."
        if p["listable"]
        else "Leave the model ID empty for the tool default or specify one."
    )
    return [start, choose, "Choose Test & add. Assign the model to a role and save the team."]


def suggest(helper, candidates, question="", target="", pinned=None):
    """One request. The model can recommend existing selections by number, never create a profile."""
    helper = selection(helper)
    choices = [helper]
    if not isinstance(candidates, list) or len(candidates) > 16:
        raise ValueError("Choose up to 16 candidate models")
    for candidate in candidates:
        option = selection(candidate)
        if option not in choices:
            choices.append(option)
    if not isinstance(question, str) or len(question) > 600 or redact(question) != question:
        raise ValueError("Use a short setup question without credentials")
    if re.search(
        r"\b(?:sk-[A-Za-z0-9_-]{10,}|AIza\w{12,}|gh[pousr]_\w{10,}|github_pat_\w+)", question
    ):
        raise ValueError("Remove any secrets from your question")
    fixed = team_config({"default": helper, "roles": {} if pinned is None else pinned})["roles"]
    if any(choice not in choices for choice in fixed.values()):
        raise ValueError("Pin only models in the candidate list")
    context = summary()
    context["pinned"] = {role: choices.index(choice) for role, choice in fixed.items()}
    if target:
        if not isinstance(target, str) or target not in context["providers"]:
            raise ValueError("Choose a provider from the list")
        context["connect_next"] = target
        context["steps"] = connection_steps(target)
        if inventory()[target]["keyEnv"]:
            context["key_variable"] = inventory()[target]["keyEnv"]
    context.update(choices=dict(enumerate(choices)), question=question)
    prompt = (
        "You are the setup guide for Jalapeño Seed Studio, a local multi-model development dashboard. "
        "Model 0 is working. Answer the user's question in plain language. "
        "Studio supplies the connection steps. Never invent credentials or installation details. "
        "Use only the given steps. Local Ollama and LM Studio presets need no keys. "
        "Choose a provider ID in providers for connect_next, or leave it empty. "
        "Keep pinned assignments intact and use existing numeric choices only. "
        "Do not ask for secrets, provide commands or links, or claim a connection was tested. "
        "Use up to 80 words. Unassigned roles use model 0. Return one JSON object like "
        '{"advice":"Short explanation","connect_next":"","assignments":{"Review":0}}. No Markdown.\n'
        + compact(context)
    )
    answer, tokens, _ = generate(helper, prompt, threading.Event())
    try:
        response = unpack(answer)
        if not isinstance(response, dict) or not isinstance(response.get("advice"), str):
            raise ValueError
        advice = response["advice"]
        assignments = response.get("assignments", {})
        suggested = response.get("connect_next")
        if not target and isinstance(suggested, str) and suggested in context["providers"]:
            target = suggested
    except (ValueError, KeyError, TypeError):
        # Small local models sometimes respond with prose. It never becomes executable configuration.
        advice = answer
        assignments = {}
    roles = fixed.copy()
    if isinstance(assignments, dict):
        for role, number in assignments.items():
            if role in ROLES and type(number) is int and 0 < number < len(choices):
                if role not in fixed and choices[number] not in fixed.values():
                    roles[role] = choices[number]
    team = team_config(dict(default=helper, roles=roles, serial=True, vision=False))
    steps = connection_steps(target) if target else []
    if target in ("ollama", "lmstudio") and re.search(
        r"\b(?:key|keys|password|token|credential|credentials)\b", advice, re.I
    ):
        advice = "Follow the local connection steps above. Keep your current model as the default."
    return dict(target=target, steps=steps, advice=advice[:2400], team=team, reportedTokens=tokens)


def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    actions = ap.add_subparsers(dest="action", required=True)
    inspect = actions.add_parser(
        "inspect", help="Show connection status without secrets or network calls"
    )
    inspect.add_argument(
        "--local", action="store_true", help="Also query the two built-in loopback model lists"
    )
    models = actions.add_parser("models", help="Query one provider catalog without a generation")
    models.add_argument("provider")
    for verb in ("test", "suggest"):
        action = actions.add_parser(verb, help="Make ONE live call, which may cost money")
        action.add_argument("provider")
        action.add_argument("model", nargs="?", default="")
        if verb == "suggest":
            action.add_argument(
                "--candidate", action="append", default=[], metavar="PROVIDER=MODEL"
            )
            action.add_argument("--pin", action="append", default=[], metavar="ROLE=PROVIDER=MODEL")
            action.add_argument("--question", default="")
            action.add_argument("--target", default="", help="Provider to connect next")
    check = actions.add_parser("validate", help="Check a proposed or installed team offline")
    check.add_argument("file", nargs="?", default=str(TEAM_FILE))
    apply = actions.add_parser("apply", help="Save a validated team after reviewing it")
    apply.add_argument("file")
    return ap


def main():
    ns = parser().parse_args()
    if ns.action == "inspect":
        data = summary()
        if ns.local:
            for name in ("ollama", "lmstudio"):
                try:
                    data["providers"][name]["models"] = list_models(name)
                except (RuntimeError, ValueError):
                    data["providers"][name]["status"] = "local catalog unavailable"
        return data
    if ns.action == "models":
        return {"models": list_models(ns.provider)}
    if ns.action in ("test", "suggest"):
        helper = dict(provider=ns.provider, model=ns.model)
        if ns.action == "test":
            return test_connection(helper)
        choices = []
        for value in ns.candidate:
            name, _, model = value.partition("=")
            choices.append(dict(provider=name, model=model))
        pinned = {}
        for value in ns.pin:
            role, name, model = value.split("=", 2)
            pinned[role] = dict(provider=name, model=model)
            choices.append(pinned[role])
        return suggest(helper, choices, ns.question, ns.target, pinned)
    raw = json.loads(Path(ns.file).read_text(encoding="utf-8-sig"))
    team = team_config(raw)
    if ns.action == "apply":
        save_team(team)
    return {"saved": ns.action == "apply", "team": team}


if __name__ == "__main__":
    try:
        print(json.dumps(main(), indent=2))
    except (ValueError, RuntimeError, OSError, TypeError) as exc:
        print(json.dumps({"error": redact(str(exc))[:300]}), file=sys.stderr)
        sys.exit(1)
