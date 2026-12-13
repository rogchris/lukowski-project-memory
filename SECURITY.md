# Security policy

No stable release is supported yet. During private evaluation only main is
maintained. Report suspected vulnerabilities privately through GitHub's
Security tab if private reporting is available. Otherwise contact the
repository owner through an existing private channel. Never put exploit
details, tokens, mail, databases or logs in issues. If no private channel is
available, request a contact method without disclosing details.

Include the affected revision, impact and a minimal synthetic reproduction.
Maintainers should acknowledge privately, assess exposure, prepare a fix
and regression test, and agree on disclosure timing with the reporter.

Keep Compose local. Anyone with Docker control can issue a token. The volume
is not encrypted by the application. Treat stored text and mail as untrusted.
Review grants, audit capacity and backup access regularly. Rotate exposed
credentials immediately. See [operations](docs/operations.md).
