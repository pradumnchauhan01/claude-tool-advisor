"""Reads a Claude Code transcript (JSON Lines) and lists the tools used.

A transcript has one JSON object per line. We only need the part that
belongs to one prompt (a "turn"): from the entry that started it to the end.
Subagents write their own transcripts next to the main one, in
<session>/subagents/*.jsonl, so those are read too.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

# "/code-review" or "/tool-advisor:advise" typed by the person.
_COMMAND_NAME = re.compile(r"<command-name>/?([^<\s]+)</command-name>")

# Text Claude Code adds by itself (command output, reminders). These are
# not prompts the person typed, so they must not start a new turn.
_NOT_A_PROMPT_PREFIXES = ("<local-command-", "<system-reminder>")


def classify(name: str, tool_input: dict | None) -> dict:
    """Say what kind of thing a tool call was.

    mcp__<server>__<tool>   -> connector (an MCP server)
    Skill with "plugin:x"   -> plugin skill
    Skill with "x"          -> skill
    anything else           -> built-in (Read, Bash, Agent, AskUserQuestion, ...)
    """
    tool_input = tool_input or {}
    if name.startswith("mcp__"):
        parts = name.split("__", 2)
        server = parts[1] if len(parts) > 1 else "unknown"
        tool = parts[2] if len(parts) > 2 else ""
        return {"kind": "connector", "name": server, "detail": tool}
    if name == "Skill":
        skill = str(tool_input.get("skill", "unknown"))
        if ":" in skill:
            plugin, _, sub = skill.partition(":")
            return {"kind": "plugin skill", "name": sub, "detail": f"plugin {plugin}"}
        return {"kind": "skill", "name": skill, "detail": ""}
    # Only MCP servers and skills come from outside Claude Code. Every other
    # tool is part of Claude Code itself, whatever its name.
    return {"kind": "built-in", "name": name, "detail": ""}


def _read_entries(path: Path) -> list[dict]:
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    entries = []
    for line in lines:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def _text_of(entry: dict) -> str | None:
    """The typed text of a user entry, or None for tool results."""
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        blocks = [b for b in content if isinstance(b, dict)]
        if any(b.get("type") == "tool_result" for b in blocks):
            return None  # a tool result is never a new prompt
        texts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        return " ".join(texts) if texts else None
    return None


def _is_user_prompt(entry: dict) -> bool:
    """True when a transcript entry looks like a prompt the person sent.

    Only used for transcripts without turn IDs. Entries marked isMeta
    (skill instructions, command caveats), command output and tool results
    are skipped, so a skill used mid-turn does not look like a new prompt.
    """
    if entry.get("type") != "user" or entry.get("isMeta"):
        return False
    text = _text_of(entry)
    if text is None:
        return False
    return not text.lstrip().startswith(_NOT_A_PROMPT_PREFIXES)


def _find_turn_start(entries: list[dict], prompt_id: str | None) -> int:
    """Index of the entry that started the turn we report on."""
    users = [(i, e) for i, e in enumerate(entries) if e.get("type") == "user"]
    # 1. The prompt_id the hooks received. A message sent while Claude is
    #    still working has another ID, so it cannot move the start.
    if prompt_id:
        for i, e in users:
            if e.get("turnPromptId") == prompt_id:
                return i
        for i, e in users:
            if e.get("promptId") == prompt_id:
                return i
    # 2. Claude Code marks the entry that starts each turn with turnPromptId.
    started = [i for i, e in users if e.get("turnPromptId")]
    if started:
        return started[-1]
    # 3. Older transcripts: the last text the person typed.
    start = 0
    for i, e in users:
        if _is_user_prompt(e):
            start = i
    return start


def _turn_finished(turn: list[dict]) -> bool:
    """False while the transcript still ends on a tool call.

    A turn ends with an assistant message whose stop_reason is not
    "tool_use". The file can lag behind, so the Stop hook may need to wait.
    """
    for entry in reversed(turn):
        if entry.get("type") == "assistant":
            reason = (entry.get("message") or {}).get("stop_reason")
            return reason != "tool_use"
    return False


def _subagent_entries(transcript: Path, turn_prompt_id: str | None,
                      since: str | None) -> list[dict]:
    """Entries that subagents wrote during the turn."""
    folder = transcript.with_suffix("") / "subagents"
    if not folder.is_dir():
        return []
    found = []
    for file in sorted(folder.glob("*.jsonl")):
        for entry in _read_entries(file):
            if turn_prompt_id and entry.get("promptId"):
                if entry["promptId"] == turn_prompt_id:
                    found.append(entry)
            elif since and str(entry.get("timestamp", "")) >= since:
                found.append(entry)
    return found


def _tool_calls(message: dict) -> list[dict]:
    content = message.get("content")
    if not isinstance(content, list):
        return []
    return [
        block for block in content
        if isinstance(block, dict) and block.get("type") == "tool_use"
    ]


def tools_used_for_latest_prompt(transcript_path: str | Path, prompt_id: str | None = None,
                                 wait_seconds: float = 0.0) -> list[dict]:
    """Return the tools used in one turn, with call counts.

    prompt_id      the turn to report on (from the hook input). Without it,
                   the latest turn is used.
    wait_seconds   how long to wait for the transcript file to catch up
                   when it still ends on a tool call.
    """
    path = Path(transcript_path)
    deadline = time.monotonic() + wait_seconds
    while True:
        entries = _read_entries(path)
        start = _find_turn_start(entries, prompt_id)
        turn = entries[start:]
        if _turn_finished(turn) or time.monotonic() >= deadline:
            break
        time.sleep(0.25)

    first = turn[0] if turn else {}
    turn_prompt_id = prompt_id or first.get("promptId")
    assistant_entries = [e for e in turn if e.get("type") == "assistant"]
    assistant_entries += [
        e for e in _subagent_entries(path, turn_prompt_id, first.get("timestamp"))
        if e.get("type") == "assistant"
    ]

    counts: dict[tuple, dict] = {}

    def add(info: dict, raw_name: str) -> None:
        key = (info["kind"], info["name"], info["detail"])
        if key not in counts:
            counts[key] = {**info, "raw_name": raw_name, "calls": 0}
        counts[key]["calls"] += 1

    # A skill the person started by typing "/name" is not a Skill tool call:
    # it only shows up in the entry that started the turn.
    first_text = _text_of(first) if first.get("type") == "user" else None
    command = _COMMAND_NAME.search(first_text or "")
    if command:
        add(classify("Skill", {"skill": command.group(1)}), "/" + command.group(1))

    for entry in assistant_entries:
        for call in _tool_calls(entry.get("message") or {}):
            name = str(call.get("name", "unknown"))
            add(classify(name, call.get("input")), name)

    return sorted(counts.values(), key=lambda u: (u["kind"], u["name"]))
