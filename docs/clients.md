# Two ways to test the handoff

## Python MCP SDK 2.3.0

The quickstart runs big_brain.demo in the container. Each invocation opens a
separate ClientSession over Streamable HTTP, discovers tools and uses a fresh
token. The planner can write. The reviewer has only knowledge.read and a
separate client grant for demo. Both represent one local operator. The demo
checks HTTP 401, a denied write and a denied project query.

To exercise the client from outside Docker, run the following in a fresh
checkout with uv 0.13.12 and the Compose service running.

```sh
docker compose exec -T brain python -m big_brain.local token | uv run --locked python examples/smoke.py
```

This invokes all four tools and prints the ID of a synthetic storage decision.
Repeat after `docker compose up --force-recreate --wait` to verify the same ID.
Each pipeline obtains a fresh token. A token copied into a GUI must be replaced
after a restart or ten minutes. Keep it out of saved project files and logs.
For a custom port export BRAIN_PORT in the client shell as well as Compose.

## Optional local inference

Use a disposable demo volume, uv and a local Ollama server. No model is included.
The two agents run as separate Python processes, with separate model requests,
MCP sessions and grants. They share the same model weights. Tool routing is
fixed in code and model choices are constrained to the synthetic contract.
The model never receives credentials or arbitrary project notes.

```sh
ollama pull qwen2.5:0.5b
docker compose up --build --wait
docker compose exec -T brain python -m big_brain.local token | uv run --locked python examples/agents.py plan
docker compose up --force-recreate --wait
docker compose exec -T brain python -m big_brain.local token reader | uv run --locked python examples/agents.py review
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
