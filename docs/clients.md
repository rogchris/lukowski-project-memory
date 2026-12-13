# Two ways to test the handoff

## Python MCP SDK 2.3.0

The quickstart runs lukowski_project_memory.demo in the container. Each invocation opens a
separate ClientSession over Streamable HTTP, discovers tools and uses a fresh
token. The planner can write. The reviewer has only knowledge.read and a
separate client grant for demo. Both represent one local operator. The demo
checks HTTP 401, a denied write and a denied project query.

To exercise the client from outside Docker, run the following in a fresh
checkout with uv 0.13.12 and the Compose service running.

```sh
docker compose exec -T brain python -m lukowski_project_memory.local token | uv run --locked python examples/smoke.py
```

This invokes all four tools and prints the ID of a synthetic storage decision.
Repeat after `docker compose up --force-recreate --wait` to verify the same ID.
Each pipeline obtains a fresh token. A token copied into a GUI must be replaced
after a restart or ten minutes. Keep it out of saved project files and logs.
For a custom port export LUKOWSKI_PROJECT_MEMORY_PORT in the client shell as well as Compose.

## Optional local inference

Use a disposable demo volume, uv and a local Ollama server. No model is included.
The two agents run as separate Python processes, with separate model requests,
MCP sessions and grants. They share the same model weights. Tool routing is
fixed in code and model choices are constrained to the synthetic contract.
The model never receives credentials or arbitrary project notes.

```sh
ollama pull qwen2.5:0.5b
docker compose up --build --wait
docker compose exec -T brain python -m lukowski_project_memory.local token | uv run --locked python examples/agents.py plan
docker compose up --force-recreate --wait
docker compose exec -T brain python -m lukowski_project_memory.local token reader | uv run --locked python examples/agents.py review
```

The first agent selects a timezone under a UTC requirement and saves it.
The second reads the decision and picks a matching invoice test fixture.
Observed with Qwen2.5 0.5B (local model ID a8b0c5157701)

```text
Planner saved invoice timezone: UTC
Reviewer selected invoice fixture: 12:00Z
```

The default model endpoint is IPv4 loopback on 11434. Set OLLAMA_PORT for
another local port. A rejected choice fails the demo. Model outputs can vary.
The script does not check every invoice rule or establish model quality.

## Codex CLI 0.177.4

Tested using the real Codex app-server over stdio on Windows, with a temporary
CODEX_HOME and no model turn. A Python MCP client saved the quickstart decision.
After recreation a separate Codex session discovered knowledge_get,
knowledge_search and project_context and retrieved the UTC entry. The writer
tool was absent. The desktop GUI was not part of this test.

For local evaluation add this to the config.toml of an isolated Codex profile.

```toml
[mcp_servers.brain]
url = "http://127.0.0.1:8765/mcp"
bearer_token_env_var = "LUKOWSKI_PROJECT_MEMORY_READER_TOKEN"
```

Set the variable in the launching shell without storing a token in TOML.
Example for PowerShell from the checkout after running the planner

```powershell
$env:LUKOWSKI_PROJECT_MEMORY_READER_TOKEN = docker compose exec -T brain python -m lukowski_project_memory.local token reader
codex mcp list
```

In a new session use project_context on demo with query UTC. Expect the
report decision. Use the actual numeric port if customized. Renew by rerunning
the assignment and starting a new process after expiry or recreation.
Clear the variable when finished. Do not send sensitive records to a model.

### When discovery works but the first call fails

The SDK demo reviewer and the local Codex reader share one identity. Discovery,
handshake and tool requests each consume capacity. Rapid reconnects can produce
HTTP 429 even with a fresh token. Codex may wrap this in a transport error or
an internal RPC error. Check the last part of the error before changing credentials.

Keep a session open where possible and honor Retry-After. The per-identity bucket
holds 12 requests and refills at 30 requests per minute. For a full cold start
after repeated attempts, leave that identity idle for 25 seconds, then reconnect
once. A 401 instead means the credential must be checked or renewed.
