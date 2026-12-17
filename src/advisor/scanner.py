"""Reads a project folder and summarises what it is built with.

Everything here is read-only. The scanner only looks at well-known files
such as package.json, pyproject.toml, requirements.txt, README.md,
.mcp.json and .claude/.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

try:
    import tomllib  # Python 3.11 and newer
except ModuleNotFoundError:  # older Python, e.g. the macOS system python3
    tomllib = None

# Words too common to say anything about a project.
STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "from", "your", "you",
    "are", "not", "use", "using", "can", "project", "install", "run",
    "file", "files", "make", "its", "all", "any", "how", "get", "set",
}


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(_read_text(path))
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _as_dict(value) -> dict:
    """Config values can have any shape (null, a list...). Use {} if not a dict."""
    return value if isinstance(value, dict) else {}


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _package_name(requirement: str) -> str:
    """'requests>=2.0' -> 'requests'."""
    return re.split(r"[<>=!~\[; ]", requirement.strip(), maxsplit=1)[0].strip()


def scan_project(root: str | Path) -> dict:
    """Return a summary dict describing the project at `root`."""
    root = Path(root).resolve()
    info: dict = {
        "name": root.name,
        "path": str(root),
        "stack": [],
        "dependencies": [],
        "mcp_servers": [],
        "claude_skills": [],
        "hooks": [],
        "readme_title": "",
        "readme_excerpt": "",
        "files_found": [],
    }

    # Node.js projects
    package_json = root / "package.json"
    if package_json.exists():
        info["files_found"].append("package.json")
        info["stack"].append("Node.js")
        data = _load_json(package_json)
        info["dependencies"] += list(_as_dict(data.get("dependencies")))
        info["dependencies"] += list(_as_dict(data.get("devDependencies")))

    # Python projects
    pyproject = root / "pyproject.toml"
    if pyproject.exists():
        info["files_found"].append("pyproject.toml")
        info["stack"].append("Python")
        if tomllib is not None:  # without tomllib, dependencies are skipped
            try:
                data = tomllib.loads(_read_text(pyproject))
            except tomllib.TOMLDecodeError:
                data = {}
            project_table = _as_dict(data.get("project"))
            for req in _as_list(project_table.get("dependencies")):
                if isinstance(req, str):
                    info["dependencies"].append(_package_name(req))

    requirements = root / "requirements.txt"
    if requirements.exists():
        info["files_found"].append("requirements.txt")
        if "Python" not in info["stack"]:
            info["stack"].append("Python")
        for line in _read_text(requirements).splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                info["dependencies"].append(_package_name(line))

    for marker, label in [("Cargo.toml", "Rust"), ("go.mod", "Go")]:
        if (root / marker).exists():
            info["files_found"].append(marker)
            info["stack"].append(label)

    # MCP servers configured for this project
    mcp_file = root / ".mcp.json"
    if mcp_file.exists():
        info["files_found"].append(".mcp.json")
        info["mcp_servers"] = sorted(_as_dict(_load_json(mcp_file).get("mcpServers")))

    # Project-level Claude Code skills and hooks
    skills_dir = root / ".claude" / "skills"
    if skills_dir.is_dir():
        try:
            info["claude_skills"] = sorted(
                p.name for p in skills_dir.iterdir() if (p / "SKILL.md").exists()
            )
        except OSError:
            pass
    settings = root / ".claude" / "settings.json"
    if settings.exists():
        info["files_found"].append(".claude/settings.json")
        info["hooks"] = sorted(_as_dict(_load_json(settings).get("hooks")))

    # README gives the purpose of the project
    for readme_name in ("README.md", "readme.md", "README.MD"):
        readme = root / readme_name
        if readme.exists():
            info["files_found"].append(readme_name)
            text = _read_text(readme)
            for line in text.splitlines():
                if line.startswith("# "):
                    info["readme_title"] = line[2:].strip()
                    break
            info["readme_excerpt"] = text[:600].strip()
            break

    info["dependencies"] = sorted(set(info["dependencies"]))
    info["project_keywords"] = sorted(_project_keywords(info))
    return info


def _project_keywords(info: dict) -> set[str]:
    """Single words that describe the project, used to match recommendations."""
    words: set[str] = set()
    for text in [info["readme_title"], info["readme_excerpt"]] + info["dependencies"]:
        words.update(re.findall(r"[a-z][a-z0-9]{2,}", text.lower()))
    words.update(s.lower() for s in info["stack"])
    return words - STOP_WORDS
