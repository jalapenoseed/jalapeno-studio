# Working with Jalapeño Seed Studio

## When someone asks you to set it up

1. Follow [SETUP.md](SETUP.md). One working text model is enough for all seven roles. Respect local-only preferences, budget and provider access.
2. Run `python3 studio_setup.py inspect` from the repository or `py -3 studio_setup.py inspect` on Windows. A chat-only assistant can use the summary from **Copy setup prompt**. Ask about missing prerequisites only.
3. Connect the user's chosen model first. Never request API keys, sign-in codes, environment dumps, CLI auth files or private run logs in chat. Have the user enter credentials on their own host. Do not send project files for setup.
4. To check loopback catalogs use `inspect --local`. Use `models PROVIDER` for an approved provider. Get the user's agreement before paid tests. Each `test` or `suggest` invocation makes one live request.
5. Help connect additional models one at a time. Avoid inventing model IDs. Validate a proposed team with `python3 studio_setup.py validate proposal.local.json`. Summarize which provider receives which inputs before saving. Apply the agreed team through the dashboard or `python3 studio_setup.py apply proposal.local.json`. Restart the dashboard after changing files.
6. Verify that the user can launch Studio. Report separately what was detected, what returned text and what still requires their sign-in. Never describe a simulated test as a live model call.

## When contributing code

Use the standard library for the core. Run `python3 verify.py` with Git installed and `python3 check_ui.py` with Playwright for dashboard changes. Keep provider commands, endpoint definitions and environment names under host control. Preserve the loopback-only default and the distinction between local and paired clients. Use synthetic data in examples and screenshots. Do not commit settings, credentials, worktrees, runs or private game assets.
