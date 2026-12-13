"""Container-local readiness probe for Unix sockets and operator loopback mode."""

import http.client
import os
import socket
from urllib.parse import urlsplit


class SocketConnection(http.client.HTTPConnection):
    def __init__(self, path: str, authority: str) -> None:
        super().__init__(authority, timeout=2)
        self._path = path

    def connect(self) -> None:
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(self.timeout)
            connection.connect(self._path)
            self.sock = connection.dup()


def main() -> int:
    try:
        connection: http.client.HTTPConnection
        if "BIG_BRAIN_HTTP_SOCKET" in os.environ:
            authority = urlsplit(os.environ["BIG_BRAIN_RESOURCE_URL"]).netloc
            connection = SocketConnection(os.environ["BIG_BRAIN_HTTP_SOCKET"], authority)
        else:
            host = os.environ.get("BIG_BRAIN_HTTP_HOST", "127.0.0.1")
            if host not in ("127.0.0.1", "::1"):
                return 1
            connection = http.client.HTTPConnection(
                host, int(os.environ.get("BIG_BRAIN_HTTP_PORT", "8765")), timeout=2
            )
        try:
            connection.request("GET", "/health/ready")
            with connection.getresponse() as response:
                return (
                    0
                    if response.status == 200 and response.read(64) == b'{"status":"ready"}'
                    else 1
                )
        finally:
            connection.close()
    except (OSError, KeyError, ValueError, http.client.HTTPException):
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
