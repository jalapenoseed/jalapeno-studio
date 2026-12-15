# Trust and data flow

Studio is a single-user desktop tool. Run it on a computer you trust. Keep the dashboard on loopback. Do not publish its port, run it as a public server or put it behind a proxy that makes remote callers appear local.

## What a provider receives

- Setup guidance sends provider IDs, connection kinds and status, the target provider and its key variable name if applicable, added model IDs, pinned roles and the setup question to the default model. A connection test sends a short fixed prompt. The setup assistant can suggest assignments from the candidate list. Advice stays text. Only the user can save a proposed team.
- Plans send goals, notes and constraints to the configured roles. Later prompts include earlier replies. Audits and edits can add excerpts, checks, diffs and, with explicit image sharing, a screenshot. Review the destinations before launch. Local software can connect to remote services. Check your runner's own settings.
- Text you type can leave your machine, including any secret you put in a goal, setup question or note. Enter keys only through the host's session key field or your environment. Session keys live in the server process. The dashboard does not return key values. Forgetting a session key restores any environment credential. A queued mission uses the selected model IDs and profile definitions, with credentials resolved when it runs.
- Keep endpoints, commands and configuration files under your control. Use a dedicated credential with the least access you need. Do not put credentials in URLs, command arguments, project tests, filenames or model IDs. Restart after editing local JSON files.

## Local permissions

A Git worktree isolates changes to tracked files. It does not sandbox commands. Project tests, Git hooks, browser pages, command adapters and external CLIs can run with your user permissions. Only use trusted projects and reviewed local configurations. CLI instructions requesting text-only analysis do not replace operating system isolation. Use a separate restricted account or container if needed.

Check `runs/` and `temp/` before sharing anything. The local queue, reports, screenshots, prompts, notes and worktrees may contain sensitive data. Keep them private. Treat provider replies and saved reports as untrusted content.

Optional phone pairing uses unencrypted HTTP on a private network. Treat the link as a credential. A paired client can read runs and notes, start plans, control the queue and incur charges. It cannot edit provider settings, manage credentials, change memory or start project checks. Use a trusted network only. Disconnect to revoke the link.

## Reporting issues

Report vulnerabilities privately to the maintainer through GitHub's private vulnerability reporting option when available. Otherwise open a minimal issue requesting a private contact channel. Do not post private details, keys or exploit instructions in public issues.
