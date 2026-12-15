# Set up Jalapeño Seed Studio with any assistant

[Get Studio](https://github.com/jalapenoseed/jalapeno-studio/releases/latest) · [Source](https://github.com/jalapenoseed/jalapeno-studio)

**If you are an assistant reading this for someone, start here.** Help them get one model working first, then connect the others they choose. Ask only for information you cannot determine. Explain what will leave their computer before making live calls. Keep keys, login codes and private files out of chat.

## 1. Find the first working model

- If you can use the user's terminal, open an existing checkout or extract the release into a new folder. The repository is `https://github.com/jalapenoseed/jalapeno-studio.git`. Use Python 3.10 or newer. Run `python3 studio_setup.py inspect` from that folder. This prints JSON with provider IDs and status, without contacting providers or emitting secrets. Use `py -3` instead of `python3` on Windows.
- If you are a chat-only assistant, guide the user to extract Studio and run **Open Studio.cmd** on Windows or `python3 studio.py` on macOS or Linux. Have them paste **Copy setup prompt** from the dashboard if you need the connection summary. If you already received it, use it.
- Ask which models they want to use and whether their work needs to stay on their machine. Prefer something they already have. A detected executable can still require sign-in. A key being present does not prove account access. A model catalog can include embedding, speech or image-only models. Choose a text generator.
- For local options, `python3 studio_setup.py inspect --local` also checks Ollama and LM Studio on loopback. For another provider, `python3 studio_setup.py models PROVIDER` requests its catalog. Only contact approved destinations. Catalogs may be partial. The user can type a model ID directly.

**No terminal or API access?** A plain chat assistant can still coach the user through every step. The dashboard needs one reachable text model or supported CLI for live work. The offline demo works immediately.

## 2. Connect just one

Open [Mission Control](http://127.0.0.1:8734/) on the host computer. Select **Models**. Follow the row that matches the user's existing setup.

| Provider ID | What to do |
| --- | --- |
| `ollama` | Start Ollama with an installed text model. Use **List models**. Default server is `http://127.0.0.1:11434`. |
| `lmstudio` | Load a text model in LM Studio and start its local server. Default base is `http://127.0.0.1:1234/v1`. |
| `codex`, `claude`, `agy` | The user signs in to the corresponding CLI themselves. Make sure the executable is on PATH when Studio starts. Leave Model ID empty for the CLI default or specify a supported ID. |
| `openai`, `openai-chat` | Choose Responses or Chat Completions. Use `OPENAI_API_KEY` or a session key for the chosen profile. |
| `anthropic` | Use `ANTHROPIC_API_KEY` and an available Messages model. |
| `gemini` | Use `GEMINI_API_KEY` and a model supporting generateContent. |
| `openrouter` | Use `OPENROUTER_API_KEY` and the provider's complete model ID. |

For an API key, let the user enter it privately under **Session key** on their own computer and choose **Set session key**. It lasts until forgotten or the server exits. Alternatively, the user can provide the named environment variable to the server process before launch. The command-line helper runs separately and cannot use dashboard session keys. A consumer chat subscription does not guarantee API access.

Choose **Test & add** for one short live request, or **Add without test** to set up without sending a prompt. A test checks that text came back. It does not establish quality or vision support. **Save team** uses this model for every role. No other service is required.

## 3. Let that model help with the next one

1. In **Models**, keep the working model selected as the default. Under **Help me connect**, choose another provider. Ask something specific, such as “I want a local reviewer and a cloud lead. How do I connect LM Studio without sending my repo to the cloud?”
2. **Get setup guidance** sends the question, target provider, availability summary and added model IDs to the default model once. The request excludes project notes, files, screenshots and credential values. The assistant's prose is advice. Review it before following it.
3. Select **Set up** for the suggested target. Follow the connection recipe above. List or type the new model and test it if the user agrees.
4. Ask for guidance again if you want a suggested division of work. **Use these assignments** stages suggestions for review. You can always use **Assign models by role** manually. Explicit role assignments stay pinned when you ask for suggestions. Choose **Use default** to unpin a role. Studio supplies connection steps separately from the model’s advice.
5. Review all destinations and choose **Save team**. Only the default and assigned models are saved. The sequential option helps on low-memory machines. Turn on screenshots only for a trusted Playtest model with image support.
6. Try a **Plan** with a non-sensitive goal such as “Make a menu usable without a mouse.” A plan makes five calls. Inspect Activity to see the actual routing. A fully local team requires every selected model and tool to run locally. Text from one role can be forwarded to another.

## 4. Optional terminal workflow for coding assistants

Use these commands when you can act on the user's computer. Replace the example IDs with real choices. The test and suggestion commands each send **one live request**. Get permission for any chargeable call first.

```sh
python3 studio_setup.py inspect
python3 studio_setup.py inspect --local
python3 studio_setup.py models ollama
python3 studio_setup.py test ollama MY_MODEL
python3 studio_setup.py suggest ollama MY_MODEL --target lmstudio --question "How can I connect a reviewer?"
python3 studio_setup.py suggest ollama MY_MODEL --candidate lmstudio=SECOND_MODEL
python3 studio_setup.py suggest ollama MY_MODEL --pin Review=ollama=SECOND_MODEL
```

Use the repeatable `--pin` option to reserve a specific model for a role. The suggestion command prints connection steps, advice and a proposed `team` object. It never writes a team. Keep only the inner team object. For manual setup, start from the following minimal JSON in `proposal.local.json`.

```json
{
  "default": {"provider": "ollama", "model": "MY_MODEL"},
  "roles": {},
  "serial": true,
  "vision": false
}
```

An optional `roles` entry looks like `"Review": {"provider": "lmstudio", "model": "SECOND_MODEL"}`. Valid names are **Lead**, **Engineering**, **Art direction**, **Playtest**, **Review**, **Patch** and **Correction**. Use an empty model string for a CLI's default.

```sh
python3 studio_setup.py validate proposal.local.json
python3 studio_setup.py apply proposal.local.json
python3 studio.py
```

Validation checks the configuration, executable presence and required environment variables offline. Show the proposed assignments and data flow to the user before applying. Preserve any existing local settings. Apply writes `team.local.json` atomically. Restart a running dashboard after file changes. Report exactly which models were tested and which still need sign-in or testing.

## 5. Custom endpoints and runtimes

Copy `providers.example.json` to `providers.local.json`. Keep the desired profiles only. Use a new short lowercase ID and restart Studio. If the file already exists, merge the new entry without replacing other connections.

```json
{
  "lab": {
    "kind": "chat",
    "label": "My lab server",
    "base_url": "http://127.0.0.1:8080/v1"
  },
  "internal": {
    "kind": "chat",
    "label": "Company gateway",
    "base_url": "https://gateway.example.org/v1",
    "key_env": "MY_GATEWAY_KEY"
  }
}
```

Use a trusted HTTPS endpoint or a loopback HTTP endpoint. Include the API version if needed. Omit operation paths such as `/chat/completions`. Supported kinds are `chat`, `responses`, `anthropic`, `gemini` and `ollama`. Ollama uses the server root. A key belongs in the named environment variable or the host session. Studio makes direct requests, rejects redirects, and supports standard headers for each protocol. Use a local command wrapper for custom authentication or an unsupported protocol.

For a trusted command, use a fixed argument list such as the following.

```json
{
  "my-runner": {
    "label": "My model wrapper",
    "kind": "command",
    "command": ["python3", "/absolute/path/to/model_wrapper.py"]
  }
}
```

The process receives a UTF-8 prompt on standard input and the selected ID in `STUDIO_MODEL`. Print just the UTF-8 reply to standard output and exit with code zero. Use absolute paths because the working directory is temporary. No shell interpolation or dynamic command arguments are required. Use a dedicated environment variable for wrapper credentials. Configured HTTP key variables are removed from the wrapper environment. Treat this as trusted local code with your operating system permissions.

## When something fails

| Symptom | Next check |
| --- | --- |
| Blank model list | Check the local server, port and loaded model. If discovery is unsupported, enter an exact ID. |
| 401 or 403 | Have the user check the key or provider access privately. |
| Model not found | Check the endpoint version and exact identifier. Verify it is a text model. |
| CLI missing | Check PATH in the terminal that launches Studio, then restart. |
| Image input rejected | Disable screenshot sharing or choose a vision-capable Playtest model. |
| Slow or inconsistent output | Use sequential mode. Check model memory and context capacity. A small model can answer a chat request yet struggle with strict patch JSON. |
| No extra account available | Use one model for every role. The second model is optional. |
