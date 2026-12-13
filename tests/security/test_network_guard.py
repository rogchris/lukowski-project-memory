import socket
import subprocess

import pytest


@pytest.mark.parametrize("family", [socket.AF_INET, socket.AF_INET6])
def test_ip_socket_creation_is_blocked(family: socket.AddressFamily) -> None:
    with pytest.raises(RuntimeError, match="Network access is disabled"):
        socket.socket(family)


def test_dns_is_blocked() -> None:
    with pytest.raises(RuntimeError, match="Network access is disabled"):
        socket.getaddrinfo("synthetic.invalid", 443)


def test_subprocess_cannot_bypass_guard() -> None:
    with pytest.raises(RuntimeError, match="Child processes are disabled"):
        subprocess.run(["synthetic-command"], check=True)
