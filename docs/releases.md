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
