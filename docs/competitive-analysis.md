# Where project memory fits

Research snapshot, 13 December 2026. We read selected source files at the
linked commits, installation guides, release notes and individual issue reports.
The source snapshots can postdate the releases. This is a qualitative review.
We did not benchmark competing systems or install them side by side. A report
indicates a concrete use case, without establishing how often it occurs.

## Mem0

[Source](https://github.com/mem0ai/mem0/blob/50d6f4435b39a94fcc410fc25b45e237849d3bc5/mem0/memory/main.py) · [Setup](https://github.com/mem0ai/mem0/blob/50d6f4435b39a94fcc410fc25b45e237849d3bc5/README.md) · [v2.2.1](https://github.com/mem0ai/mem0/releases/tag/v2.2.1) · [Issue #7636](https://github.com/mem0ai/mem0/issues/7636)

The Python SDK (pip install mem0ai) separates vector stores and embedders.
This is useful for semantic recall from conversational input. Its Compose option
offers a service boundary. Choosing providers, storage and inference settings
adds decisions for someone who only wants to retain a deployment decision.
Issue 7636 asks to skip embedding unchanged updates. The 2.2.1 release also
addresses cases where rejected writes were reported as successes.

**Implication.** Keep explicit receipts and verify retries against durable
storage. Lukowski Project Memory needs no embedding call for a write or lookup. Its word
search will miss a paraphrase that shares no terms.

## Graphiti

[Source](https://github.com/getzep/graphiti/blob/d34b01a4c3931ee320ced9ac72756075f970d3d1/mcp_server/src/graphiti_mcp_server.py) · [Setup](https://github.com/getzep/graphiti/blob/d34b01a4c3931ee320ced9ac72756075f970d3d1/README.md) · [v1.0.0rc1](https://github.com/getzep/graphiti/releases/tag/v1.0.0rc1) · [Issue #2223](https://github.com/getzep/graphiti/issues/2223)

Graphiti models temporal relationships. Its MCP server requires explicit group
selection. The Python guide includes graph database choices such as FalkorDB
and a local variant, plus model and embedding configuration. The 1.0 RC
flags breaking changes. Issue 2223 describes concurrent ingestion workers
for a single group. [Issue 1977](https://github.com/getzep/graphiti/issues/1977)
requests project-aware routing and bounded queues.

**Implication.** Keep the requested project visible, require a matching
server-side grant and test concurrent retries. Lukowski Project Memory can link replacement
decisions without operating a graph service. Use a temporal graph when the
question spans relationships and historical entities.

## MCP Memory Service

[Source](https://github.com/doobidoo/mcp-memory-service/blob/821155aa201a7a84f1e1f05ac1cf5799b4ca1acf/src/mcp_memory_service/consolidation/associations.py) · [Setup](https://github.com/doobidoo/mcp-memory-service/blob/821155aa201a7a84f1e1f05ac1cf5799b4ca1acf/README.md) · [v13.3.0](https://github.com/doobidoo/mcp-memory-service/releases/tag/v13.3.0) · [Issue #2165](https://github.com/doobidoo/mcp-memory-service/issues/2165)

The SQLite extra and uvx launcher are appealing for local users. Its association
engine excludes generated association records from its candidates. Scheduled
clustering and compression solve a broader maintenance problem. Release 13.3.0
mentions migration away from older retrieval calls. Closed issue 2165 describes
a dashboard storing a different type from the one selected.

**Implication.** Preserve the kind at the API boundary and exclude superseded
items from review. Keep a reproducible example tied to the actual SDK. A uvx
launcher could be shorter than our Compose setup for users with Python already
installed. Our preview intentionally avoids a dashboard or scheduler.

## Hindsight

[Source](https://github.com/hindsightai/hindsight/blob/fe2a6ddba4b05af7a0acced50cc207bcc97ec001/hindsight-api-slim/hindsight_api/engine/consolidation/consolidator.py) · [Setup](https://github.com/hindsightai/hindsight/blob/fe2a6ddba4b05af7a0acced50cc207bcc97ec001/README.md) · [v1.3.2](https://github.com/hindsightai/hindsight/releases/tag/v1.3.2) · [Issue #7382](https://github.com/hindsightai/hindsight/issues/7382)

Docker and Python are documented entry points. The consolidator creates
observations in background work after retain operations. Version 1.3.2 includes
an agent framework integration. Issue 7382 describes memory banks with multiple
audiences and observation scopes. Once generated summaries exist, it matters
which audience can see the derived facts.

**Implication.** Keep the preview review tool within one project and return
only identifiers. Source access never grants permission to export a cross-project
summary. Users wanting generated reflections will find the offline report limited.

## MCP reference memory server

[Source](https://github.com/modelcontextprotocol/servers/blob/172e0d52ae4add9ce7bbade3bfa842fce34157ce/src/memory/index.ts) · [Setup](https://github.com/modelcontextprotocol/servers/blob/172e0d52ae4add9ce7bbade3bfa842fce34157ce/src/memory/README.md) · [v2.8.0](https://github.com/modelcontextprotocol/servers/releases/tag/v2.8.0) · [Issue #5767](https://github.com/modelcontextprotocol/servers/issues/5767)

Its entity, relation and observation workflow uses a configurable memory file.
The reference guide offers npx with Node 24+ and Streamable HTTP. The monorepo
release lists packages individually. Issue 5767 records a resolved memory-file
symlink issue and links to the earlier fix. This is historical evidence of a
storage requirement, not a finding about the current release.

**Implication.** Keep private file modes, symlink rejection and backup checks.
An npx demo is attractive for a solo developer. For handoffs the extra setup
here buys separate read/write grants, explicit project authorization and an
audit trail. Do not equate separate files with a permissions model.

## Product decision

**Audience.** Developers moving between coding assistants, reviewers and
automation on a trusted host. The recurring problem is losing the reason for
a change or giving a reviewer excessive access to the project.

**Tagline.** Keep decisions across sessions. Control access by project.

**Short description.** Self-hosted project memory for MCP agents.

**GitHub description.** Self-hosted project memory for MCP agents. Record
decisions once, retrieve them across sessions and enforce project access
with SQLite and scoped grants.

The useful distinction is the combination of explicit writes, a retriable
receipt, replaceable decisions, read-only client access and a recoverable
SQLite store. These are individually established techniques. We make no
claim of exclusivity or higher retrieval accuracy. A reviewer checking a
timestamp rule and an agent resuming work after a restart are testable
examples. Our main remaining friction is token renewal and configuration
beyond the local demo. Prioritize client guides and restore validation before
adding infrastructure or model-based consolidation.
