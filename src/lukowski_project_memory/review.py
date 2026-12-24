"""Let a person decide on proposed entries in a terminal."""

import argparse
import os
import sys
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from uuid import uuid4

from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.local import ISSUER
from lukowski_project_memory.modules.knowledge.module import Store
from lukowski_project_memory.modules.knowledge.proposals import DecisionError, Proposal, Proposals
from lukowski_project_memory.security.audit import AuditLog
from lukowski_project_memory.security.files import read_private
from lukowski_project_memory.security.tokens import Principal
from lukowski_project_memory.transports.stdio import (
    default_data_dir,
    directory_option,
    prepare_data_dir,
    project_option,
    select_driver,
)


def printable(text: str) -> str:
    """Show control, format and separator characters instead of letting a terminal act on them."""
    return "".join(
        char
        if char == " " or unicodedata.category(char)[0] not in "CZ"
        else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


def _block(text: str) -> str:
    # The margin keeps multi-line text from imitating the prompt below it.
    return "\n".join(f"  | {printable(line)}" for line in text.split("\n"))


def describe(proposal: Proposal) -> str:
    parts = [
        f"{proposal.kind} for project {proposal.project}, proposed {proposal.created_at}",
        _block(proposal.title),
        "  |",
        _block(proposal.body),
    ]
    if proposal.supersedes is not None:
        parts += [
            "Replaces this entry:",
            _block(proposal.replaced_title or ""),
            "  |",
            _block(proposal.replaced_body or ""),
        ]
    return "\n".join(parts)


class Reviewer:
    def __init__(self, data: Path) -> None:
        if not (data / "knowledge.sqlite3").exists():
            raise ConfigurationError("There is no project memory in this directory yet.")
        store = Store(data, select_driver())
        store.initialize()
        self.proposals = Proposals(store)
        self.proposals.initialize()
        self._audit = AuditLog(data / "audit.jsonl", read_private(data / "audit-key", 32))
        self._actor = self._audit.principal_tag(Principal(ISSUER, "local", "review", frozenset()))

    def decide(self, proposal: Proposal, *, approve: bool) -> None:
        request = uuid4().hex

        def record(outcome: str) -> None:
            self._audit.write(request, self._actor, "review", outcome, duration_ms=0)

        record("STARTED")
        try:
            self.proposals.decide(proposal.id, approve=approve)
        except BaseException:
            record("TOOL_FAILED")
            raise
        record("APPROVED" if approve else "REJECTED")


def _ask() -> str:
    while True:
        answer = input("[a]pprove, [r]eject, [s]kip or [q]uit? ").strip().lower()
        if answer in {"a", "r", "s", "q"}:
            return answer


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="lukowski-project-memory review", description=__doc__, allow_abbrev=False
    )
    parser.add_argument("--project", type=project_option, metavar="NAME")
    parser.add_argument("--data-dir", type=directory_option, metavar="PATH")
    parser.add_argument("--list", action="store_true", help="show pending proposals and exit")
    args = parser.parse_args(argv)
    if not args.list and not (sys.stdin.isatty() and sys.stdout.isatty()):
        parser.exit(2, "Run the review yourself in a terminal, or use --list.\n")
    try:
        os.umask(0o077)
        reviewer = Reviewer(prepare_data_dir(args.data_dir or default_data_dir(os.environ)))
        pending = reviewer.proposals.pending(args.project)
        if not pending:
            print("No pending proposals.")
            return 0
        for number, proposal in enumerate(pending, start=1):
            print(f"\n[{number}/{len(pending)}] {describe(proposal)}")
            if args.list:
                continue
            answer = _ask()
            if answer == "q":
                break
            if answer == "s":
                continue
            try:
                reviewer.decide(proposal, approve=answer == "a")
            except DecisionError as error:
                print(error)
            else:
                print("Approved." if answer == "a" else "Rejected.")
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
    except ConfigurationError as error:
        print(error, file=sys.stderr)
        return 2
    except Exception:
        print("The review failed. Check access to the data directory.", file=sys.stderr)
        return 1
    return 0
