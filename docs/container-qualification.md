# Alpine container qualification

## Architecture decision

Alpine Stable remains the container baseline. Debian 13 Trixie Slim with
Astral CPython 3.12.16 build 20261211 loaded patched SQLite 3.55.0 on both
platforms. The Debian candidate passed 131 tests per architecture and the
Compose MCP and restore rehearsal on AMD64 and emulated ARM64.

The December 14, 2026 Trivy database reported 188 Debian package findings
per architecture, including 46 high and none critical, after official
glibc, OpenSSL and zstd updates. Debian's system sqlite-libs equivalent
was present even though LPM loaded Astral's static SQLite. The Astral build
also added static-library source and notice reconciliation, including
Berkeley DB 6.0.19 under the Sleepycat license.

| Local measurement | Alpine | Debian/Astral |
| --- | --- | --- |
| Image size AMD64 / ARM64 | 120.7 / 124.3 MB | 318.2 / 330.9 MB |
| AMD64 median readiness over three runs | 2.312 s | 1.360 s |
| AMD64 median idle memory | 56.37 MiB | 58.14 MiB |

The measurements used one Docker Desktop host and exclude pull time.
There was no native ARM64 performance measurement. The shorter Debian startup
does not outweigh its unresolved package and distribution work. Alpine still
needs the embedded FTS5 fix. Trivy did not flag that independently tracked fix.

## Automatic Stable update

The daily watch runs at 05:23 UTC and scans both pinned builds. On main it
also queries the official Alpine v3.25 Stable indexes. An automatic update
requires the same sqlite-libs revision on AMD64 and ARM64, a SQLite release
at least 3.55.0 whose upstream tag contains the
[FTS5 fix](https://github.com/sqlite/sqlite/commit/65be0b20fddbd3df668814d2bddc8c95e0c4d570),
and the source ID published by SQLite for that release. A lower-version
vendor backport requires explicit maintainer verification.

The watcher opens one draft PR per package version and dispatches native
AMD64 and ARM64 requalification. The Dockerfile pins the official signed
Stable package in the shared Python stage. The workflow verifies the package
version and loaded SQLite source ID, checks FTS5 and dynamic linkage, runs the
test suite and exercises the exact image with the Compose handoff and full
restore rehearsal. It reports dependency, image and secret scans and retains
the runtime inventories, source commit, checksums and SBOMs for seven days.
Candidate image archives stay on the runners.
The PR is never merged automatically. GitHub may also require maintainer
approval for ordinary PR-triggered checks on bot-created PRs.

## Corresponding source and notices

The held baseline inventory maps six wheel-bundled libgcc libraries across
AMD64 and ARM64. The cryptography copies match Alpine GCC 14.2.0-r6.
The pydantic-core and rpds-py copies match the documented GCC 12.4.0
rust-musl-cross toolchain. A local redistribution rehearsal verified the
matching archives, Alpine recipe inputs, GCC runtime exception and other
upstream notices, native inventories and per-platform SBOMs. The GCC
exception applies under its stated conditions to combinations with
independent modules. Copied libgcc retains its own source and notice duties.

Before any distribution, regenerate the applicable source inventory from
the exact post-fix package set on both platforms. Include corresponding
upstream code, build scripts and patches, complete license and copyright
notices, and instructions covering applicable replacement or relinking
rights. Check inherited layers as well as the final filesystem. Preserve
Python, Rust and OpenSSL notices and applicable MPL source availability.
Use concrete source revisions and content checksums. The held baseline
bundle cannot stand in for the changed sqlite-libs revision.

## Release without changing the source tag

1. Merge the reviewed SQLite pin. Create the separate
   `container-v0.1.0` tag only after approving that exact source commit.
   Keep the source and PyPI `v0.1.0` artifacts intact.
2. Run Alpine container requalification on the container tag. Review and
   retain the successful run and both runtime inventories. Complete the updated
   corresponding-source bundle and notices.
3. On the separately approved container release, make
   `corresponding-source.tar.gz` and `container-source-review.json` available.
   The JSON must record `source_commit`, `corresponding_source_sha256` and
   `runtime_inventory_sha256` with `amd64` and `arm64` entries. Review all values
   against the inventories from the native qualification run.
4. Only after explicit publication approval, set the exact tag deployment
   policy and the `GHCR_RELEASE_APPROVED_SHA`, `GHCR_QUALIFICATION_RUN` and
   `GHCR_LICENSE_REVIEW_SHA256` variables in the `ghcr` environment.
   Re-enable the publishing workflow and dispatch from the container tag.
   It verifies the successful run, independent checksums, publicly
   available corresponding source before rebuilding the approved reference.
   It compares the rebuilt runtimes with both reviewed inventories and
   repeats the scans before registry login.
   It then uploads the checked images without an architecture change.
5. Verify the resulting GHCR index and platform digests and the source
   download. Remove the release approval variables. Keep the workflow
   disabled between approved releases.
