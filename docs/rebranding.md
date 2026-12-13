# Upgrading a private preview to Lukowski Project Memory

The previous preview used BIG BRAIN as its product name. Use lukowski-project-memory for the distribution and command, and
lukowski_project_memory for Python imports. Rename direct configuration keys from BIG_BRAIN_*
to LUKOWSKI_PROJECT_MEMORY_* and the Compose port setting from BRAIN_PORT to LUKOWSKI_PROJECT_MEMORY_PORT. Keep
the Compose-only LUKOWSKI_PROJECT_MEMORY_PORT and local client token variables out of the
direct CLI process environment, which validates its configuration prefix.
Use a fresh virtual environment to avoid retaining the old command.

The MCP initialize response now identifies the server as lukowski-project-memory. Update client
registration names as needed and generate fresh local tokens after recreation.
The MCP path, tool names, scopes, project IDs, data paths and SQLite schema are
unchanged. External issuer and grant configuration can keep the same values
when the endpoint URL stays the same.

Keep the existing Compose project name with docker compose -p or
COMPOSE_PROJECT_NAME to keep using its memory volume. The service key brain
and volume key memory are preserved. If changing the project name, create a
cold backup with the previous checkout and restore it into an empty destination
volume with the new checkout. Preserve the audit key with the database to keep
request receipts stable. Follow the [operating guide](operations.md). Keep a
verified backup before switching. Return to the previous checkout and settings
if rollback is needed.
