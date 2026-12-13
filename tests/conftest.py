"""Prevent accidental network use in the Python process running standard tests."""

import socket
import sys


class NetworkBlockedError(RuntimeError):
    """A standard test attempted to access the network."""


_NETWORK_FAMILIES = {socket.AF_INET, socket.AF_INET6}
if hasattr(socket, "AF_PACKET"):
    _NETWORK_FAMILIES.add(socket.AF_PACKET)

_DNS_EVENTS = {
    "socket.getaddrinfo",
    "socket.gethostbyaddr",
    "socket.gethostbyname",
    "socket.gethostbyname_ex",
    "socket.getnameinfo",
}


def _block_network(event: str, args: tuple[object, ...]) -> None:
    if event in _DNS_EVENTS or (event == "socket.__new__" and args[1] in _NETWORK_FAMILIES):
        raise NetworkBlockedError("Network access is disabled during standard tests.")
    if event in {"socket.connect", "socket.bind", "socket.sendto", "socket.sendmsg"}:
        sock = args[0]
        if isinstance(sock, socket.socket) and sock.family in _NETWORK_FAMILIES:
            raise NetworkBlockedError("Network access is disabled during standard tests.")
    if event in {
        "subprocess.Popen",
        "os.system",
        "os.posix_spawn",
        "os.exec",
        "os.fork",
        "os.forkpty",
        "os.spawn",
    }:
        raise NetworkBlockedError("Child processes are disabled during standard tests.")


sys.addaudithook(_block_network)
