---
name: model-notes
description: Set, inspect or remove instructions for a specific local Ollama model or provider on an Arc Forge OpenClaw agent. Use when the user wants different guidance after switching models, or wants to check whether Model Notes is active.
---

# Model Notes

Use the existing gateway and its configured agent ID. Keep the guidance separate from model selection, shared agent instructions and credentials.

## Check before editing

1. Run `openclaw plugins inspect model-instructions --json` as the gateway operator. Check the ID, loaded state and source directory. Report a missing or disabled plugin. Respect an existing opt-out.
2. Check that the target agent matches `plugins.entries.model-instructions.config.agentId`. The plugin handles one agent per installation. Preserve other profiles. Never paste private instructions, configuration dumps or credentials into chat.
3. Confirm local inference. The picker needs an explicit Ollama provider, a loopback HTTP URL and model IDs present in the local inventory. Skip cloud models, remote inference and OpenRouter. If no model qualifies, leave settings alone.

## Change a note

Run `node picker.mjs <agent-id>` from the loaded plugin directory using Node 24 or later. For a wrapped CLI, set `OPENCLAW_CLI_ENTRYPOINT` to the installed absolute path of `openclaw.mjs`. On Cato the existing Model Notes launcher also opens this picker.

Choose the exact model row for a model-specific request. Choose a provider row only for guidance that applies to every eligible model there. The provider note comes first, then the model note. Keep each note to one line of at most 2,000 characters. An empty instruction removes the selected note.

Review the effective guidance, press Enter at the number prompt and confirm only the requested changes. If a concurrent edit prevents saving, reread the current rules before retrying. Never put secrets in notes. The hook receives conversation access and can modify prompts. It matches IDs and ignores message contents.

## Verify

Wait for reload. Use fresh chats on the selected model and another available model to check scope. A previous reply in the same chat can influence the next answer. If local inference is unavailable, report the configuration check separately from a live test. Avoid provisioning a machine, changing providers or upgrading OpenClaw for this check.

See the [Platform guide](https://github.com/arcforgelabs/platform/tree/main/extensions/model-instructions) for package requirements and configuration.
