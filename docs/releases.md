# Releases and private adoption

Keep main green. Use reviewed pull requests from short-lived branches.
Use Semantic Versioning with tags such as v0.1.0 or v0.2.0-rc.1. During 0.x
describe breaking changes explicitly. Reserve patch releases for compatible fixes.

1. Prepare a release PR updating pyproject.toml, uv.lock and CHANGELOG.md.
   Record compatibility, migration, security changes and recovery steps.
2. Check CI, dependency licenses, image findings and a fresh Compose install.
   Require explicit approval for licensing and initial publication.
3. Tag the exact tested main commit and create a GitHub Release from that tag.
   Review the generated notes, add upgrade instructions and mark previews
   as prereleases. Never move a released tag. Publishing does not deploy.

## Adopt a release downstream

1. Select a stable release and record the tag, commit and previous adopted
   revision in a private change record. Verify the tag against the release
   and check signatures if provided.
2. Download source into a separate clean directory. Compare it to the last
   adopted upstream source. For the first import map the Python package,
   environment prefix, IMAP host, grants and storage paths explicitly.
3. In a private upgrade branch apply only reviewed product changes. Keep
   private overlays, secrets, data and deployment files outside the import.
   Never add a writable upstream remote to a production checkout.
4. Test with synthetic data and a restored isolated backup. Check schema,
   permissions, search, retries, audit, backup and rollback. Obtain operator
   approval before a maintenance window.
5. Snapshot the current data and configuration, retain the previous image,
   then deploy manually. Verify readiness and representative permitted and
   denied requests. On failure stop writes, preserve new data and restore
   the previous compatible image, configuration and snapshot together.

Develop reusable fixes in a separate upstream checkout with synthetic
reproductions. No private branch push, automatic mirror, runtime link or
deployment webhook is needed.

## Preview preparation

The manually triggered Preview build workflow rebuilds locally on the runner,
scans the image and records the source archive checksum and image ID. It has
read-only repository permissions. It cannot publish a package, tag or release.
Use CI on the same commit for restore and authorization tests. Record the
Docker and BuildKit versions, architecture, digest and scanner DB timestamp.
The base manifests and Python dependency versions are pinned. Image metadata
and build timestamps may vary. Byte-identical image digests are not guaranteed.

For GHCR, first confirm package ownership and private visibility separately.
Keep the source build as the default. After approval, a private package should
be linked through the OCI source label, versioned by commit and pulled by
digest. Verify a new private pull with read:packages and repeat the handoff
before advertising it. Do not rely on repository visibility for package
visibility. Do not publish images until redistribution requirements are clear.
See [GitHub's container guide](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

## 0.1.0 publication gate

The package version is staged before release. Never tag the pending-license
commit. The project name also needs explicit clearance. The similarly named
PyPI distribution is unrelated. Do not upload this project there.

After owner approval, commit the approved license, the package metadata,
notices and final release notes, remove preview-only caveats that no longer
apply and repeat all checks at the resulting SHA. Create an annotated tag
only for the approved commit. Retest the public clone as an anonymous user.
The manual Preview build never pushes.

Container publishing uses a separate approved container tag and the exact
native qualification artifacts. The [container release runbook](container-qualification.md#release-without-changing-the-source-tag)
defines the evidence and corresponding-source gate. GHCR remains disabled
until explicit approval and closure of both the security and license gates.

## Source-only public preview

The [preview architecture](adr/0001-preview-storage-and-runtime.md) remains
SQLite with Alpine Stable. Source visibility and container distribution are
separate owner decisions. Treat a source-only preview as source availability,
with the native path supported only on a verified patched runtime. The current
Dockerfile and Compose path are affected and must be marked unavailable for
recommended use while the image gate is blocked.

Before making source public:

1. Verify Python's loaded SQLite and FTS5 on at least one supported native
   configuration using the [runtime requirements](operations.md#sqlite-security-and-backup-trust).
   Record the interpreter, SQLite version, source ID and vendor fix evidence.
2. On the exact candidate SHA verify a fresh locked install, the native test
   suite, MCP handoff and persistence, and backup and isolated restore using
   that runtime. Verify licenses, notices, the source archive checksum,
   dependency audit and the complete Git history secret scan. Review any
   findings before requesting approval.
3. Review the README and release notes as an anonymous visitor would see them.
   Route users to the verified native setup and state that the current Compose
   build and container are held. If no native configuration qualifies, keep
   the source preview on hold as well.
4. Obtain explicit owner launch approval before changing visibility or
   publishing a tag or Release. Leave registry approvals unset. If a fixed
   image requires a subsequent source change, qualify a subsequent revision
   and update the container release workflow for its approved tag. Keep the
   source preview tag immutable.

## Container security watch

The watch scans both Alpine builds daily at 05:23 UTC. The
[Stable update procedure](container-qualification.md#automatic-stable-update)
describes the automatic draft PR and both-platform requalification.