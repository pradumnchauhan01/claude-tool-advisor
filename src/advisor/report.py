"""Builds the terminal and Markdown reports."""

from __future__ import annotations

from datetime import datetime


def _short(text: str, width: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= width else text[: width - 3] + "..."


def _matches(rec: dict, use: dict) -> bool:
    """True when a used tool is the one a recommendation asked for.

    Skills must match by exact name. Connectors match by MCP server name.
    The tool's detail (e.g. Figma's "weave_run_tool") is never used, so a
    hint like "run" cannot match an unrelated connector tool.
    """
    hints = [hint.lower() for hint in rec.get("tools", [])]
    name = use["name"].lower()
    if use["kind"] == "connector":
        return rec.get("kind") == "connector" and any(hint in name for hint in hints)
    if use["kind"] in ("skill", "plugin skill"):
        return rec.get("kind") in ("skill", "plugin") and name in hints
    return False


def compare(recommended: list[dict], used: list[dict]) -> dict:
    """Match recommendations to real tool use."""
    external_used = [u for u in used if u["kind"] != "built-in"]
    followed, not_followed = [], []
    for rec in recommended:
        hit = any(_matches(rec, u) for u in external_used)
        (followed if hit else not_followed).append(rec["name"])

    unrecommended = [
        u["name"] for u in external_used
        if not any(_matches(rec, u) for rec in recommended)
    ]
    return {
        "followed": followed,
        "not_followed": not_followed,
        "used_but_not_recommended": sorted(set(unrecommended)),
    }


def terminal_pre(prompt: str, recommendations: list[dict], project: dict) -> str:
    lines = [f"Tool Advisor | project: {project['name']}"]
    if project["stack"]:
        lines.append("Stack: " + ", ".join(project["stack"]))
    lines.append(f'Prompt: "{_short(prompt, 60)}"')
    if not recommendations:
        lines.append("No strong recommendations for this prompt.")
    for rec in recommendations:
        lines.append(f"  - [{rec['kind']}] {rec['name']}: {rec['why']}")
    return "\n".join(lines)


def terminal_post(comparison: dict, used: list[dict]) -> str:
    external = [u for u in used if u["kind"] != "built-in"]
    lines = ["Tool Advisor | tools used for this prompt"]
    if not external:
        lines.append("  No plugins, connectors or skills were used.")
    for u in external:
        lines.append(f"  - {u['kind']}: {u['name']} ({u['calls']} call(s))")
    if comparison["followed"]:
        lines.append("Recommended and used: " + ", ".join(comparison["followed"]))
    if comparison["not_followed"]:
        lines.append("Recommended but not used: " + ", ".join(comparison["not_followed"]))
    return "\n".join(lines)


def markdown_report(prompt: str, project: dict, recommendations: list[dict],
                    used: list[dict] | None = None, comparison: dict | None = None) -> str:
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    out = [
        f"# Tool report: {project['name']}",
        "",
        f"_Generated {now}_",
        "",
        "## Prompt",
        "",
        f"> {_short(prompt, 500)}",
        "",
        "## Project context",
        "",
        f"- Stack: {', '.join(project['stack']) or 'not detected'}",
        f"- Dependencies found: {len(project['dependencies'])}",
        f"- MCP servers configured: {', '.join(project['mcp_servers']) or 'none'}",
        f"- Project skills: {', '.join(project['claude_skills']) or 'none'}",
        "",
        "## Recommended before answering",
        "",
    ]
    if recommendations:
        out += ["| Tool | Kind | Why | Score |", "| --- | --- | --- | --- |"]
        for rec in recommendations:
            out.append(f"| {rec['name']} | {rec['kind']} | {rec['why']} | {rec['score']} |")
    else:
        out.append("No strong recommendations for this prompt.")

    if used is not None and comparison is not None:
        out += ["", "## Actually used after answering", ""]
        if used:
            out += ["| Kind | Name | Detail | Calls |", "| --- | --- | --- | --- |"]
            for u in used:
                out.append(f"| {u['kind']} | {u['name']} | {u['detail'] or '-'} | {u['calls']} |")
        else:
            out.append("No tools were called.")
        out += [
            "",
            "## Comparison",
            "",
            f"- Recommended and used: {', '.join(comparison['followed']) or 'none'}",
            f"- Recommended but not used: {', '.join(comparison['not_followed']) or 'none'}",
            f"- Used but not recommended: {', '.join(comparison['used_but_not_recommended']) or 'none'}",
        ]
    out.append("")
    return "\n".join(out)
