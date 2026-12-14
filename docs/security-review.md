# Runtime and authorization review

13 December 2026. Baseline Debian 13.8, SQLite 3.46.1. The earlier HIGH and
CRITICAL scan counted 47 package matches across eleven advisories. Repeated
binary packages from one source package account for much of the count.
The pinned official Python 3.12.16 Alpine 3.25 image carries SQLite 3.54.1.
It removes the Debian update step, changes libc to musl and keeps FTS5.
Build checks exercise the loaded SQLite library. The project still uses the
standard Python sqlite3 module. Inspect the linked library separately on hosts
running Python directly.

## Baseline findings

The links go to the [Debian tracker](https://security-tracker.debian.org).
Exposure below is a defensive assessment from package and application behavior.
No exploit testing was performed.

| Advisory | Baseline applicability | Candidate disposition |
|---|---|---|
| [CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720) | ncurses terminal handling. No interactive terminal UI in the server. | Alpine ncurses packages reviewed separately by scanner. |
| [CVE-2026-119373](https://security-tracker.debian.org/tracker/CVE-2026-119373) | FTS5 is active. The affected detail=none prefix path differs from our default full-detail table and quoted literal search. | SQLite newer than the upstream 3.54.0 fix. |
| [CVE-2026-119374](https://security-tracker.debian.org/tracker/CVE-2026-119374) | FTS5 index corruption and FTS secure delete. The API does not import indexes or enable the FTS secure-delete option. Restored files remain a trust boundary. | SQLite 3.54.1. Accept trusted archives only. |
| [CVE-2026-119379](https://security-tracker.debian.org/tracker/CVE-2026-119379) | Session changeset application. No changeset API or import worker in Lukowski Project Memory. | SQLite 3.54.1. |
| [CVE-2026-16742](https://security-tracker.debian.org/tracker/CVE-2026-16742) | systemd-homed record handling. No home service or systemd login flow. | Debian systemd packages removed. |
| [CVE-2026-54369](https://security-tracker.debian.org/tracker/CVE-2026-54369) | ACL handling on filesystem paths. The server uses private files and no ACL administration. | Debian libacl package removed. |
| [CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642) | util-linux mount helper error handling. No mount commands in server. | No Debian mount tooling. Compose drops all capabilities. |
| [CVE-2026-78408](https://security-tracker.debian.org/tracker/CVE-2026-78408) | nsenter cgroup handling. No namespace management by the application. | No Debian util-linux suite. No host Docker socket. |
| [CVE-2026-78409](https://security-tracker.debian.org/tracker/CVE-2026-78409) | Mount subdirectory handling. The service does not construct mounts from requests. | Debian mount suite removed. Fixed named volume configuration. |
| [CVE-2026-78410](https://security-tracker.debian.org/tracker/CVE-2026-78410) | Restricted bind mounts. No bind-mount requests exposed by MCP. | Debian mount suite removed. Docker host remains trusted. |
| [CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538) | Perl Archive::Tar. The service has no Perl archive path. | No Perl restoration utility. Only trusted, validated cold snapshots. |

## Remaining risks and checks

- The stock local launcher uses a random RSA key in private tmpfs. The verifier
  requires RS256, token type, key ID, issuer, exact audience, identity and a
  maximum lifetime of 600 seconds. A new process invalidates prior tokens.
  Grants restrict the reader independently of scope. The audit key is persistent.
  A missing key with an existing database stops startup. Protect both backups and
  Docker privileges. Anyone with container control can mint a writer token.
- The HTTP checks cover Host, Origin, missing/invalid credentials, changed grants,
  per-object denial, concurrency, deadlines and private file permissions. An
  audit failure withholds the result. A committed write may need an idempotent retry.
  There is no individual token revocation list. Rotate the key by recreating
  the local service. Keep the Docker network isolated.
- SQLite files, backups and notes are plaintext. Treat content as untrusted.
  Protect filesystem access separately from MCP. The offline review runs with
  operator privileges. Do not use the example archive helper on untrusted input.
- The image contains Alpine components with GPL, LGPL, MPL and unclassified
  license labels. Review obligations separately from CVE severity before shipping.
  Trivy cannot establish absence of flaws, including issues missing from vendor feeds.
- Rebuild on every release. Run Gitleaks in directory and Git modes, Ruff, pytest,
  pip-audit and the full restore exercise. Scan each built platform with
  `trivy image --scanners vuln,secret,misconfig,license IMAGE` and the exported
  source with `trivy fs --scanners vuln,secret,misconfig,license .`.
  Do not restrict severity or suppress unfixed results. Review the actual
  packages and DB timestamp before drawing comparisons. See [policy](../SECURITY.md).

## Current FTS5 release gate

The November 2026 [upstream fix](https://github.com/sqlite/sqlite/commit/65be0b20fddbd3df668814d2bddc8c95e0c4d570)
is distinct from the earlier fixes in the table. The current container
qualification is blocked. See the [affected installation paths and safe
operation requirements](operations.md#sqlite-security-and-backup-trust).
