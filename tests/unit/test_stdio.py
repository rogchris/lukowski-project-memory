import sqlite3
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from lukowski_project_memory import __main__ as cli
from lukowski_project_memory.config import ConfigurationError
from lukowski_project_memory.modules.knowledge.module import AddInput, SearchInput, Store
from lukowski_project_memory.transports import stdio


@pytest.mark.parametrize(
    "args",
    [
        ["--stdio"],
        ["--stdio", "--project", "Shop"],
        ["--stdio", "--project", "../shop"],
        ["--stdio", "--project", "shop\n"],
        ["--stdio", "--project", "shop", "--data-dir", "relative"],
        ["--stdio", "--project", "shop", "--read"],
        ["--stdio", "--project", "shop", "--http"],
        ["--stdio", "--project", "shop", "--propose", "--read-only"],
    ],
)
def test_invalid_options_never_start_a_server(
    monkeypatch: pytest.MonkeyPatch, args: list[str]
) -> None:
    monkeypatch.setattr(stdio, "serve", lambda *_, **__: pytest.fail("Server started."))
    with pytest.raises(SystemExit) as stopped:
        cli.main(args)
    assert stopped.value.code == 2


def test_options_select_projects_and_access(tmp_path: Path) -> None:
    args = stdio.parse(
        ["--stdio", "--project", "a", "--project", "b", "--project", "a", "--read-only"]
        + ["--data-dir", str(tmp_path)]
    )
    assert (args.project, args.role, args.data_dir) == (["a", "b"], "reader", tmp_path)
    with pytest.raises(SystemExit):
        stdio.parse(["--stdio", *(f"--project=p{n}" for n in range(17))])


def test_default_directory_follows_xdg(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", "/home/synthetic")
    fallback = Path("/home/synthetic/.local/share/lukowski-project-memory")
    assert stdio.default_data_dir({}) == fallback
    assert stdio.default_data_dir({"XDG_DATA_HOME": "relative"}) == fallback
    assert stdio.default_data_dir({"XDG_DATA_HOME": "/data"}) == Path(
        "/data/lukowski-project-memory"
    )


def test_data_directory_is_created_private_and_checked(tmp_path: Path) -> None:
    path = stdio.prepare_data_dir(tmp_path / "share" / "memory")
    assert stat.S_IMODE(path.stat().st_mode) == 0o700
    assert stdio.prepare_data_dir(path) == path
    path.chmod(0o755)
    with pytest.raises(ConfigurationError):
        stdio.prepare_data_dir(path)
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "share")
    with pytest.raises(ConfigurationError):
        stdio.prepare_data_dir(link)


def test_unpatched_python_falls_back_to_the_packaged_sqlite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sqlean = pytest.importorskip("sqlean")
    monkeypatch.setattr(sqlite3, "sqlite_version_info", (3, 45, 1))
    assert stdio.select_driver() is sqlean
    monkeypatch.setattr(sqlean, "sqlite_version_info", (3, 54, 1))
    with pytest.raises(ConfigurationError):
        stdio.select_driver()


def test_unverified_source_of_the_fixed_version_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(stdio, "_FTS_FIX_SOURCE", "0" * 64)
    fake = SimpleNamespace(
        sqlite_version_info=(3, 55, 0), connect=sqlite3.connect, Error=sqlite3.Error
    )
    assert not stdio.patched(fake)


def test_packaged_sqlite_shares_the_store_format(tmp_path: Path) -> None:
    sqlean = pytest.importorskip("sqlean")
    tmp_path.chmod(0o700)
    entry = AddInput(
        project="shop", kind="decision", title="Time", body="Use UTC.", request_key="a"
    )
    packaged = Store(tmp_path, sqlean)
    packaged.initialize()
    saved = packaged.add(entry, "writer")
    standard = Store(tmp_path)
    standard.initialize()
    assert standard.add(entry, "writer") == saved
    query = SearchInput(project="shop", query="utc")
    assert standard.search(query) == packaged.search(query)


def test_missing_audit_key_is_explained(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = stdio.prepare_data_dir(tmp_path / "memory")
    (data / "knowledge.sqlite3").touch(0o600)
    monkeypatch.setattr(stdio, "configure_logging", lambda: None)
    assert cli.main(["--stdio", "--project", "shop", "--data-dir", str(data)]) == 2
    captured = capsys.readouterr()
    assert "audit-key" in captured.err and captured.out == ""
