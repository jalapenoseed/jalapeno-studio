# Jalapeño Seed Studio

A local agent development environment for people who want their AI models to work together. Give the team a brief, follow each role live, and download the result. **One working text model can fill every role.** You can add a second model just for review, use different providers for every step, or stay entirely local.

[Download Studio](https://github.com/jalapenoseed/jalapeno-studio/releases/latest) · [Setup guide](SETUP.md) · [Agent instructions](AGENTS.md) · [MIT license](LICENSE)

## Let your assistant set it up

Paste this into a chat or coding assistant you already use.

> Help me set up Jalapeño Seed Studio using the models I already have. Read https://raw.githubusercontent.com/jalapenoseed/jalapeno-studio/main/SETUP.md and follow the assistant walkthrough. Start with one working model, then help me connect the others. Keep keys out of chat and ask before spending money.

If your assistant cannot open links, give it [SETUP.md](SETUP.md) directly. If you have Studio open, **Copy setup prompt** includes an inventory of connection types and availability. Review it before pasting it into another service.

## Run it yourself

1. Extract the ZIP or clone this repo. Use Python 3.10 or newer. The dashboard, model adapters and planning queue use the standard library.
2. On Windows, double-click **Open Studio.cmd** or run `py -3 studio.py`. On macOS and Linux, run `python3 studio.py` from the extracted folder. Open [Mission Control](http://127.0.0.1:8734/) if it doesn't open automatically.
3. Try **Run demo** offline. To work with your own model, choose **Models**, pick a provider and use **List models** or enter an ID. A supported signed-in CLI can use its default model.
4. **Test & add** sends one short request. **Add without test** skips it. Choose **Save team** to use the first model for everything.
5. To expand the team, choose **Help me connect**, pick a provider, then **Get setup guidance**. Add the next model, review the assignments and save. Each request for guidance calls your default model once.

![Mission Control on first launch](docs/mission-control.png)

## Connections

| What you have | How to connect |
| --- | --- |
| Ollama or LM Studio | Start its local server, list the available models and choose one that generates text. |
| Codex, Claude Code or Antigravity | Sign in through the CLI on the host. Choose that CLI and use its default or specify a model ID. |
| OpenAI, Anthropic, Gemini or OpenRouter | Use your own API key in the host session or a named environment variable. |
| A compatible server such as vLLM or llama.cpp | Add its base URL as a local profile. |
| Another runtime or internal model | Use a trusted fixed command that reads the prompt on standard input and prints the answer. |

Studio supplies no model weights, credentials or subscriptions. Model access, pricing, tool behavior and image support depend on the provider. Chat-only accounts can guide setup even if they cannot run missions directly. See [connection recipes and limitations](SETUP.md).

![Connecting a first model and asking it to help](docs/models.png)

## How missions work

A lead divides the brief among Engineering, Art direction and Playtest. A fresh Review request evaluates their work. Each step has a separate prompt, even when one model does everything. Specialists run sequentially by default in the dashboard. Turn that off to run them in parallel. Patch and Correction are optional editing roles.

| Mode | What happens |
| --- | --- |
| Offline demo | Runs a scripted example. No project or model access. |
| Plan | Five calls pass the goal, constraints, saved notes and team replies between the chosen models. No project files are attached. |
| Local checks | Runs your configured checks in a detached Git worktree or inspects a Blender or Unreal project locally. No model calls. |
| Live audit | Adds check results and inventory to a plan. Engineering receives selected excerpts. Playtest can receive the first screenshot if you enable it. |
| CSS patch | Adds exact replacements in allowlisted CSS files, a fresh review of the diff and one possible retry. Six to eight calls for a completed edit. |
| Combine patches | Applies up to four previous patches from the same revision in a new worktree. Checks the result and shares the candidate diff for review. |

The workbench never automatically merges, pushes or deploys patches. Read the diff and test the result. Playtest suggestions are proposals. Local checks are the record of what ran.

### Projects and local data

- **General** works with no project. For file access, copy [projects.example.json](projects.example.json) to `projects.json`, keep only your own entries and use absolute paths. Restart Studio. Git projects use committed HEAD. The optional page check requires Playwright for Python and Chromium. Blender uses its command-line runtime. Unreal inventory reads project metadata without launching the editor.
- **Memory** stores per-project notes. The queue captures the selected team and notes at submission. Keep the server awake for delayed jobs. Pause prevents new starts. Stop requests cancellation. A provider may finish or charge for an already submitted request.
- **Limits** enforce a call maximum and check reported tokens and dollar amounts between requests. Some providers report no cost. Concurrent calls can cross a threshold. Set spending limits with your provider. Setup calls are separate from mission budgets.
- **Storage** stays in the extracted folder. Keep `runs/`, temporary files and local settings private. Retained Git worktrees use disk space. Check `git worktree list` in the original repo and preserve any changes before using `git worktree remove` on a clean, unused checkout.
- **Pair phone** is optional. The one-hour link uses unencrypted HTTP on a private network. Anyone with the link can read mission data, queue plans using your accounts, and pause or stop jobs. Disconnect it when done. Provider settings and project actions stay on the host. Read [SECURITY.md](SECURITY.md) before enabling it.

## Verify and contribute

Run `python3 verify.py` or **Verify Studio.cmd** with Git installed. It uses test doubles, a disposable repository and a loopback HTTP server. For browser checks install Playwright, run `python3 -m playwright install chromium`, then `python3 check_ui.py`. These tests use no live model accounts.

New adapters belong in [providers.py](providers.py). Include a fixture and tests for malformed replies. Keep credentials, real project paths and run data out of pull requests.

Original Studio code is available under [MIT](LICENSE). [NOTICE](NOTICE) and [QR-LICENSE.txt](QR-LICENSE.txt) cover the bundled QR renderer.
