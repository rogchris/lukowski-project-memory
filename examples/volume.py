"""Cold backup or restore of a stopped local Compose volume. Trusted archives only."""

import argparse
import os
import subprocess
import tarfile
from pathlib import Path

REQUIRED = {"knowledge.sqlite3", "audit-key", "audit.jsonl"}
ALLOWED = REQUIRED | {"knowledge.sqlite3-shm", "knowledge.sqlite3-wal"}


def validate(path: Path) -> None:
    seen = set()
    with tarfile.open(path, "r:") as archive:
        for member in archive:
            if member.name == "." and member.isdir():
                continue
            name = member.name.removeprefix("./")
            if (
                not member.isfile()
                or name not in ALLOWED
                or name in seen
                or member.mode & 0o7077
                or member.uid != 10001
                or member.gid != 10001
            ):
                raise ValueError("Unexpected archive member, owner or permissions.")
            seen.add(name)
    if not REQUIRED <= seen:
        raise ValueError("Incomplete memory archive.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "restore"))
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    compose = ["docker", "compose"]
    if subprocess.check_output([*compose, "ps", "--status", "running", "-q", "brain"]).strip():
        raise SystemExit("Stop brain before taking or restoring a snapshot.")
    run = [*compose, "run", "--rm", "--no-deps", "-T", "--entrypoint", "sh", "brain", "-ec"]
    if args.action == "backup":
        os.umask(0o077)
        with args.archive.open("xb") as target:
            subprocess.run([*run, "cd /data && tar cf - ."], stdout=target, check=True)
        validate(args.archive)
        print("Snapshot complete. Protect it like the original volume.")
    else:
        validate(args.archive)
        with args.archive.open("rb") as source:
            subprocess.run(
                [
                    *run,
                    'cd /data && test -z "$(ls -A)" || '
                    '{ echo "Restore requires an empty volume." >&2; exit 1; }; '
                    "umask 077; tar xf -",
                ],
                stdin=source,
                check=True,
            )
        print("Snapshot restored. Verify the isolated copy before use.")


if __name__ == "__main__":
    main()
