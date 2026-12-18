# OpenCode on Foundry

Internal, text-only Hosted Agent pilot for OpenCode 1.19.6. A Python Responses server on port 8088 runs one non-interactive CLI turn. OpenCode uses `@ai-sdk/openai` and calls the Azure OpenAI `/openai/v1` endpoint with a short-lived Entra token. No API key or gateway is needed.

## Local checks

From `opencode-foundry`, with Python 3.13:

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r src/requirements.txt
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

For the full local smoke test, install `opencode-ai@1.19.6` and set `OPENCODE_TEST_BINARY` to the executable path before running the same command. It uses a loopback mock model, not an Azure account. To start the actual local service for a manually selected Azure model, use `python src/main.py` from that environment with the OpenCode binary on `PATH`, the model environment variables below, and `OPENCODE_SESSION_ROOT` set to a dedicated scratch directory. The server binds to loopback in local mode; the local Azure identity needs model access.

## Deploy the pilot

1. Select the Azure subscription and region in a dedicated `azd` environment. Set `AZURE_RESOURCE_GROUP` and `AZURE_AI_PROJECT_NAME` to the intended new resource names, `ENABLE_HOSTED_AGENTS=true`, and `ENABLE_CAPABILITY_HOST=false` for Basic Agent Setup. Run the provisioning preview before applying it. The manifest provisions a Foundry project and a Global Standard `gpt-5-mini` deployment (10k TPM). Application Insights and Log Analytics are disabled. The `linux/amd64` image is built remotely in ACR.
2. After provisioning, verify that the Foundry **project managed identity** has pull access to the project-connected ACR. Set `AZURE_AI_MODEL_DEPLOYMENT_NAME` to `gpt-5-mini` and `AZURE_OPENAI_BASE_URL` to the provisioned account's `https://<account>.openai.azure.com/openai/v1` endpoint. Do not use the project endpoint as the model URL.
3. Follow [Deploy a hosted agent](https://learn.microsoft.com/azure/foundry/agents/how-to/deploy-hosted-agent#deploy-using-the-azure-developer-cli-or-visual-studio-code). After deploying and obtaining the new **agent runtime identity**, grant it **Cognitive Services OpenAI User** on the Foundry account serving the model. Wait for the version to become `active` and for the role assignment to propagate before its first test call.
4. From a minimum-permission Entra caller, create a [Responses conversation](https://learn.microsoft.com/azure/foundry/agents/how-to/manage-hosted-sessions#sessions-versus-conversations) and reuse its ID on each turn. In conversation A, write and read a synthetic text file; in conversation B, verify the file isn't present. Stop or idle A's **compute**, not its persistent session, and then invoke A again. Confirm that both the file and prior OpenCode context survive. Record cold, warm, and resumed latency separately. If telemetry is enabled later, check traces for unintended content.

## Read-only commands

- `/review notes.txt` delegates a summary of one regular UTF-8 file (up to 8 KiB) in the current conversation's workspace. It rejects absolute paths, traversal, and symlinks. It is an explicit adapter-managed subagent, not automatic OpenCode `task` delegation.
- `/web https://example.org/ Summarize this page` fetches a public HTTPS page without a domain allowlist and answers the optional request after the URL. A message starting with a bare HTTPS URL works too. HTML or plain text up to 2 MiB is supported. URL credentials, custom ports, and query parameters are rejected, except for the public GitHub Changelog `label` filter (for example, `https://github.blog/changelog/?label=copilot`). It validates DNS answers at connection time and checks each redirect. No browser, cookies, proxies from the environment, web search, or site authentication are used. A remote site sees the requested URL; do not put private data into it.
- Both commands use a fresh tool-free OpenCode reader with no main-session history and a disposable workspace. Only bounded source text goes to the model. Web responses include the final source URL. JavaScript-driven or large pages may not be readable.

## Pilot boundaries

- The handler accepts foreground user text only. It serializes calls within the sandbox, rejects prompts over 16 KiB, and cancels or times out the CLI process group. Failed or interrupted writes are not rolled back; don't blindly retry them.
- On Foundry, workspaces, the OpenCode conversation database, and the CLI session mapping live beneath the platform's persistent `$HOME`. Workspaces are partitioned by trusted Foundry caller and conversation. Use ordinary volume-backed sessions, not memory snapshots. The local service does not authenticate callers and must not be exposed off-loopback.
- OpenCode starts with a fresh child home and trusted, image-bundled configuration. Project config discovery and external plugins are disabled; the tool allowlist is read/write/edit within its scratch workspace. The child does not inherit the server's environment. CLI stderr is not logged, and AgentServer prompt/response tracing is disabled; conversation storage still retains content for session continuity.
- The Responses handler rejects file inputs. The pilot does not connect repositories or enable Bash, MCP, native OpenCode web or task tools, or Foundry compute exec. Foundry file APIs are separate from the handler; grant pilot participants only invoke access and verify that file upload and compute exec are denied before onboarding them. The public-page checks are application-level controls, not an infrastructure egress policy.
