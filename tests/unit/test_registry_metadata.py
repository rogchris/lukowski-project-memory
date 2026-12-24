"""Keep Registry metadata aligned with the Python distribution."""

import json
import re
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
    assert options == ["--stdio", "--project", "--propose"]
    assert parse(["--stdio", "--project", "my-app", "--propose"]).project == ["my-app"]
    assert server["description"] == project["description"]
    assert len(server["description"]) <= 100
    assert f"<!-- mcp-name: {server['name']} -->" in (root / "README.md").read_text(
        encoding="utf-8"
    )


def test_readme_works_outside_the_repository() -> None:
    readme = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
    targets = re.findall(r'\]\(([^)\s]+)\)|src="([^"]+)"', readme)
    assert targets
    for markdown, image in targets:
        assert (markdown or image).startswith(("https://", "#"))
