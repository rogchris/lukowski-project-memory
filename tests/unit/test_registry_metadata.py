"""Keep Registry metadata aligned with the Python distribution."""

import json
import tomllib
from pathlib import Path

from lukowski_project_memory.transports.stdio import parse


def test_registry_metadata_matches_distribution() -> None:
    root = Path(__file__).resolve().parents[2]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    server = json.loads((root / "server.json").read_text(encoding="utf-8"))
    package = server["packages"][0]
    assert server["version"] == package["version"] == project["version"]
    assert package["registryType"] == "pypi"
    assert package["identifier"] == project["name"]
    assert package["transport"]["type"] == "stdio"
    options = [argument["name"] for argument in package["packageArguments"]]
    assert options == ["--stdio", "--project"]
    assert parse(["--stdio", "--project", "my-app"]).project == ["my-app"]
    assert f"<!-- mcp-name: {server['name']} -->" in (root / "README.md").read_text(
        encoding="utf-8"
    )
