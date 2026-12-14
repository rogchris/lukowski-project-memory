# Glama build and MCP checks

Glama expects an MCP subprocess on stdin and stdout. The default LPM Docker
command selects HTTP and requires a private security configuration, so it
cannot be used as the Glama process. The Glama Dockerfile uses the explicit
`--glama` mode and verifies the patched SQLite runtime during the build and
at startup. It does not expose a TCP port.

## Glama build form

Open the server's [Dockerfile admin page](https://glama.ai/mcp/servers/rogchris/lukowski-project-memory/admin/dockerfile).
Use the checkout containing this guide.

| Field | Value |
| --- | --- |
| Base image | `debian:trixie-slim` (Glama's generated image) |
| Node.js version | `24` |
| Python version | `3.12.16` |
| Pinned commit SHA | Leave blank to use the current default branch. The form only accepts default-branch commits. |
| Placeholder parameters | `{}` |
| Diagnostic files | Leave blank. |

**Build steps**

```json
[
  "uv sync --locked --no-default-groups --no-editable --no-managed-python --python /usr/local/bin/python",
  ".venv/bin/python -c \"from lukowski_project_memory.transports.glama import _check_runtime; _check_runtime()\"",
  ".venv/bin/python examples/glama-smoke.py /app/.venv/bin/lukowski-project-memory --glama"
]
```

For a pre-merge build, prepend the following build step with the full SHA
of the reviewed commit. This selects the PR code after Glama checks out the
default branch.

```text
git fetch --depth=1 origin FULL_SHA && git checkout --detach FETCH_HEAD
```

**CMD arguments**

```json
[".venv/bin/lukowski-project-memory", "--glama"]
```

Glama adds its `mcp-proxy --` wrapper automatically.

**Environment variables JSON schema**

```json
{"type":"object","properties":{},"required":[]}
```

The build checks that Glama's Python runtime includes the patched SQLite
and exercises MCP tool calls before Glama starts its own handshake probe.

### Custom Dockerfile

For a form with a Dockerfile path and context, use `Dockerfile.glama` and `.`.
If the form takes a Dockerfile body, paste the complete contents of
[`Dockerfile.glama`](../Dockerfile.glama). That file already sets the command.
If the form overrides Docker CMD with a full argument array, copy this value.

```json
["/opt/venv/bin/lukowski-project-memory", "--glama"]
```

When retaining an existing **patched** Glama image whose ENTRYPOINT is already
`/opt/venv/bin/lukowski-project-memory`, set only `["--glama"]` as its CMD args.
Either image must contain the updated source. An image installed from the
published 0.1.0 wheel predates this option.

Use **Build** in Glama to run its build test without publishing a release.
The [Glama release guide](https://glama.ai/blog/2026-03-15-how-to-make-a-release)
documents the separate release publication action.

## Expected tool surface

The private process has one scoped writer identity for project `demo`. It
starts without data or provisioned credentials. It bootstraps short-lived,
audience-bound credentials internally and applies LPM's scopes, per-project
grants, audit and request limits. Glama is responsible for authenticating
connections to its gateway. A shared process cannot distinguish gateway
users, so keep its credentials and deployment private. No mail module,
production files or existing data volumes are used. The data and audit log
are temporary and are removed after the process shuts down. Use the existing
HTTP/Compose setup for persistent installations.

`tools/list` returns `knowledge_add`, `knowledge_get`, `knowledge_search` and
`project_context`. Try `knowledge_add` with these arguments.

```json
{"project":"demo","kind":"decision","title":"Time standard","body":"Store project timestamps in UTC.","request_key":"glama-utc-v1"}
```

Call `project_context` with `{"project":"demo","query":"UTC"}`. An attempt to
read or write another project should fail.

## Reproduce the build test

```sh
docker build -f Dockerfile.glama -t lpm-glama-local .
uv sync --locked
uv run --locked --no-sync python examples/glama-smoke.py \
  docker run --rm -i --network none --read-only \
  --tmpfs /tmp:mode=1777,size=16m,noexec,nosuid,nodev \
  --cap-drop ALL --security-opt no-new-privileges lpm-glama-local
```

The test uses the MCP SDK to exercise both the legacy `initialize` handshake
and modern `server/discover` over a real subprocess. It also checks all four
tools, project isolation and fresh state after restart.
