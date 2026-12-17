"""Command-line entry point.

Commands:
  scan                         summarise the project
  analyze "<prompt>"           recommend tools before answering
  analyze --stdin              same, reading the prompt from standard input
  usage --transcript FILE      report tools used after answering
  hook pre|post                read Claude Code hook input from stdin

Reports are saved in <project>/.advisor/reports/. The latest
recommendation of each session is kept in <project>/.advisor/state/.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

from advisor import report
from advisor.recommender import recommend
from advisor.scanner import scan_project
from advisor.tracker import tools_used_for_latest_prompt

# Files that mark the top folder of a project.
_ROOT_MARKERS = ("package.json", "pyproject.toml", "requirements.txt", "Cargo.toml",
                 "go.mod", ".mcp.json")

# How long the Stop hook waits for the transcript file to catch up.
_TRANSCRIPT_WAIT_SECONDS = 5.0


def find_project_root(start: str) -> str:
    """The project folder that `start` is in.

    Claude Code sets CLAUDE_PROJECT_DIR for hooks. Otherwise, walk up from
    `start` to the nearest folder with .git, then to the nearest folder with
    a project file. The home folder and above are never used, so a stray
    file there cannot make the whole home folder "the project".
    """
    here = Path(start).resolve()
    env_dir = os.environ.get("CLAUDE_PROJECT_DIR")
    if env_dir:
        env_path = Path(env_dir).resolve()
        if env_path.is_dir() and (here == env_path or env_path in here.parents):
            return str(env_path)
    home = Path.home().resolve()
    candidates = [d for d in [here, *here.parents]
                  if d != home and d not in home.parents]
    for folder in candidates:
        if (folder / ".git").exists():
            return str(folder)
    for folder in candidates:
        if any((folder / marker).exists() for marker in _ROOT_MARKERS):
            return str(folder)
    return str(here)


def _advisor_dir(project_path: str) -> Path:
    path = Path(project_path) / ".advisor"
    (path / "reports").mkdir(parents=True, exist_ok=True)
    (path / "state").mkdir(parents=True, exist_ok=True)
    # Reports contain prompt text: keep the whole folder out of Git.
    gitignore = path / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text("# Created by Tool Advisor: reports may contain prompt text.\n*\n",
                             encoding="utf-8")
    return path


def _state_file(project_path: str, session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id)[:100] or "cli"
    return _advisor_dir(project_path) / "state" / f"{safe}.json"


def _save_state(project_path: str, session_id: str, prompt_id: str | None,
                prompt: str, recs: list[dict]) -> None:
    _state_file(project_path, session_id).write_text(
        json.dumps({"session_id": session_id, "prompt_id": prompt_id,
                    "prompt": prompt, "recommended": recs}, indent=2),
        encoding="utf-8",
    )


def _load_state(project_path: str, session_id: str) -> dict:
    path = _state_file(project_path, session_id)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_report(project_path: str, name: str, text: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = _advisor_dir(project_path) / "reports" / f"{stamp}-{name}.md"
    path.write_text(text, encoding="utf-8")
    return path


def run_pre(prompt: str, project_path: str, session_id: str = "cli",
            prompt_id: str | None = None) -> tuple[str, Path]:
    project = scan_project(project_path)
    recs = recommend(prompt, set(project["project_keywords"]))
    terminal = report.terminal_pre(prompt, recs, project)
    md = report.markdown_report(prompt, project, recs)
    md_path = _save_report(project_path, "pre", md)
    _save_state(project_path, session_id, prompt_id, prompt, recs)
    return terminal, md_path


def run_post(transcript: str, project_path: str, session_id: str = "cli",
             prompt_id: str | None = None, wait_seconds: float = 0.0) -> tuple[str, Path]:
    project = scan_project(project_path)
    state = _load_state(project_path, session_id)
    prompt = state.get("prompt") or "(unknown prompt)"
    recs = state.get("recommended", [])
    used = tools_used_for_latest_prompt(
        transcript, prompt_id=state.get("prompt_id") or prompt_id, wait_seconds=wait_seconds
    )
    comparison = report.compare(recs, used)
    terminal = report.terminal_post(comparison, used)
    md = report.markdown_report(prompt, project, recs, used, comparison)
    md_path = _save_report(project_path, "post", md)
    return terminal, md_path


def _show_user(message: str) -> None:
    """Print hook output the way Claude Code shows it to the user.

    With exit code 0, Claude Code hides stderr, and plain stdout from a
    UserPromptSubmit hook goes to Claude, not the user. A JSON object with
    "systemMessage" is shown to the user.
    """
    print(json.dumps({"systemMessage": message}))


def _hook(stage: str) -> int:
    """Hooks must never block Claude: always exit 0, never raise."""
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError:
        data = {}
    start_dir = data.get("cwd") or os.getcwd()
    session_id = str(data.get("session_id") or "unknown")
    prompt_id = data.get("prompt_id")
    try:
        project_path = find_project_root(start_dir)
        if stage == "pre":
            # Forget this session's previous prompt first, so the Stop hook
            # never compares against it, even if this step fails.
            _state_file(project_path, session_id).unlink(missing_ok=True)
            prompt = data.get("prompt", "")
            if not prompt:
                _save_state(project_path, session_id, prompt_id, "", [])
                return 0
            terminal, md_path = run_pre(prompt, project_path, session_id, prompt_id)
        else:
            transcript = data.get("transcript_path", "")
            if not transcript:
                return 0
            terminal, md_path = run_post(transcript, project_path, session_id, prompt_id,
                                         wait_seconds=_TRANSCRIPT_WAIT_SECONDS)
        _show_user(f"{terminal}\nFull report: {md_path}")
    except Exception as error:  # noqa: BLE001 - a hook must not crash Claude
        _show_user(f"Tool Advisor skipped ({error})")
    return 0


def main(argv: list[str] | None = None) -> int:
    # Shared option, accepted both before and after the command name.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--path", default=None,
                        help="project folder (default: the project around the current folder)")

    parser = argparse.ArgumentParser(prog="advisor", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter,
                                     parents=[common])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("scan", parents=[common], help="summarise the project")

    analyze = sub.add_parser("analyze", parents=[common], help="recommend tools for a prompt")
    analyze.add_argument("prompt", nargs="?", help="the prompt you plan to send to Claude")
    analyze.add_argument("--stdin", action="store_true",
                         help="read the prompt from standard input (safe for any text)")

    usage = sub.add_parser("usage", parents=[common], help="report tools used after a prompt")
    usage.add_argument("--transcript", required=True, help="path to the transcript .jsonl file")

    hook = sub.add_parser("hook", parents=[common], help="run from a Claude Code hook")
    hook.add_argument("stage", choices=["pre", "post"])

    args = parser.parse_args(argv)
    if args.command == "hook":
        return _hook(args.stage)

    path = args.path or find_project_root(os.getcwd())

    if args.command == "scan":
        info = scan_project(path)
        print(json.dumps({k: v for k, v in info.items() if k != "readme_excerpt"}, indent=2))
        return 0
    if args.command == "analyze":
        prompt = sys.stdin.read().strip() if args.stdin else (args.prompt or "")
        if not prompt:
            parser.error("give a prompt, or pass --stdin and send it on standard input")
        terminal, md_path = run_pre(prompt, path)
        print(terminal)
        print(f"Full report: {md_path}")
        return 0
    if args.command == "usage":
        terminal, md_path = run_post(args.transcript, path)
        print(terminal)
        print(f"Full report: {md_path}")
        return 0
    return 1
