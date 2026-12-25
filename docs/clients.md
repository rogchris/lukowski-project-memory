# Connect clients

## Local stdio

The client starts the server as a child process. See the [quick start](../README.md#quick-start)
for Claude Code, Codex and Cursor. Other clients need the same command and arguments.

Checked on Linux with the quick start commands:

| Client | Version | Checked |
| --- | --- | --- |
| Codex | 0.180.0 | Starts the server, lists its tools and stores a proposal. |
| Cursor CLI | 2026.12.23-045d656 | Starts the server and lists its tools. |

These checks called the tools directly, without a model.

| Option | Effect |
| --- | --- |
| `--stdio` | Serve one local client over stdin and stdout. |
| `--project NAME` | Project this client may use. Repeat it for up to 16 projects. Other names are refused. |
| `--propose` | Replace `knowledge_add` with `knowledge_propose`. New entries wait for a person. |
| `--read-only` | Hide `knowledge_add` and reject calls to it. |
| `--data-dir PATH` | Absolute storage directory. The default is `$XDG_DATA_HOME/lukowski-project-memory`, or `~/.local/share/lukowski-project-memory`. |

Several clients can run at the same time on one directory. It must belong to you with
mode 0700 and holds the database, the audit log and its key. Back up all three together
while no client is running.

### Approve proposals

Run `lukowski-project-memory review` in a terminal to approve, reject or skip each pending
proposal. A replacement is shown with the entry it replaces. `--project` limits the review to one
project and `--list` only prints. Use the same `--data-dir` as the clients.

- Proposals do not appear in search, context or lookups before approval.
- An approved entry keeps its id. The audit log records each decision without its text.
- A rejected proposal stays rejected when an agent submits the same text again.
- A project holds up to 100 pending proposals.
- Control characters in proposed text are shown as escapes.

The review refuses to run without a terminal. That stops an accidental run by an agent, not a
determined one. See the next section.

### What the options do not protect

`--propose`, `--read-only` and `--project` limit what a client can do through MCP. They do not
isolate programs running under your account. An agent with shell access can open the
files, start a second server with other options or drive the review from a simulated terminal. Use separate accounts or the HTTP
service when you need that boundary.

Each server process allows a burst of 12 requests, then 30 per minute. A client that exceeds
this receives `Request limit exceeded` and can retry after a few seconds.

Python 3.12, 3.13 and 3.14 are supported on Linux. The server uses Python's own SQLite
if it carries the [required fix](operations.md#sqlite-security-and-backup-trust) and the
`sqlean.py` build of SQLite 3.55.0 otherwise. macOS is untested. Native Windows is unsupported.

To check an installation from a checkout, run this with a temporary directory.

```sh
uv run --locked python examples/stdio-smoke.py .venv/bin/lukowski-project-memory
```

## Python MCP SDK 2.3.0

The quickstart runs lukowski_project_memory.demo in the container. Each invocation opens a
separate ClientSession over Streamable HTTP, discovers tools and uses a fresh
token. The planner can write. The reviewer has only knowledge.read and a
separate client grant for demo. Both represent one local operator. The demo
checks HTTP 401, a denied write and a denied project query.

To exercise the client from outside Docker, run the following in a fresh
checkout with uv 0.13.15 and the Compose service running.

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
