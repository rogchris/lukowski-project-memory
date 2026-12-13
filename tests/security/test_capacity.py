import pytest

from lukowski_project_memory.logging import Event
from lukowski_project_memory.security import audit


def test_audit_warns_once_and_still_enforces_limit(tmp_path, caplog, monkeypatch):
    tmp_path.chmod(0o700)
    path = tmp_path / "audit"
    log = audit.AuditLog(path, bytes(32))
    monkeypatch.setattr(audit, "_MAX_AUDIT_BYTES", 10000)
    with path.open("ab") as file:
        file.truncate(9000)
    for _ in range(2):
        log.write("request", None, None, "ok", duration_ms=1)
    assert [r.msg for r in caplog.records] == [Event.AUDIT_NEAR_CAPACITY]
    with path.open("ab") as file:
        file.truncate(10000)
    with pytest.raises(OSError):
        log.write("request", None, None, "ok", duration_ms=1)
