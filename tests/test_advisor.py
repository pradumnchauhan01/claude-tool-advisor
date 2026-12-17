import io
import json
import os
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from advisor import cli, report, scanner  # noqa: E402
from advisor.recommender import recommend  # noqa: E402
from advisor.scanner import scan_project  # noqa: E402
from advisor.tracker import classify, tools_used_for_latest_prompt  # noqa: E402


class ClassifyTests(unittest.TestCase):
    def test_mcp_tool_is_connector(self):
        info = classify("mcp__github__create_issue", {})
        self.assertEqual(info["kind"], "connector")
        self.assertEqual(info["name"], "github")
        self.assertEqual(info["detail"], "create_issue")

    def test_plugin_skill(self):
        info = classify("Skill", {"skill": "code-review:code-review"})
        self.assertEqual(info["kind"], "plugin skill")
        self.assertEqual(info["name"], "code-review")

    def test_built_in(self):
        self.assertEqual(classify("Read", {})["kind"], "built-in")


class RecommenderTests(unittest.TestCase):
    def test_prompt_keyword_recommends_tool(self):
        recs = recommend("Review this pull request for bugs", set())
        names = [r["name"] for r in recs]
        self.assertIn("Code review skill", names)

    def test_whole_word_match_only(self):
        # "pr" must not match inside "project"
        recs = recommend("Plan the project roadmap", set())
        self.assertNotIn("Code review skill", [r["name"] for r in recs])

    def test_project_alone_does_not_recommend(self):
        # A dashboard project must not get chart tools for an unrelated prompt.
        self.assertEqual(recommend("Reply with only the word hello", {"dashboard", "chart"}), [])

    def test_project_keywords_add_score(self):
        without = recommend("draw a chart", set())
        with_ctx = recommend("draw a chart", {"dashboard"})
        self.assertGreater(with_ctx[0]["score"], without[0]["score"])


class ScannerTests(unittest.TestCase):
    def test_scans_node_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({
                "dependencies": {"react": "^18.0.0"},
                "devDependencies": {"vite": "^5.0.0"},
            }))
            (root / "README.md").write_text("# Shop Dashboard\n\nA sales dashboard.")
            (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"github": {}}}))
            info = scan_project(root)
            self.assertIn("Node.js", info["stack"])
            self.assertIn("react", info["dependencies"])
            self.assertEqual(info["readme_title"], "Shop Dashboard")
            self.assertEqual(info["mcp_servers"], ["github"])
            self.assertIn("dashboard", info["project_keywords"])

    def test_scans_python_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text("requests>=2.31\n# comment\nrich\n")
            info = scan_project(root)
            self.assertIn("Python", info["stack"])
            self.assertEqual(info["dependencies"], ["requests", "rich"])


class TranscriptTests(unittest.TestCase):
    def test_only_latest_prompt_counts(self):
        lines = [
            {"type": "user", "message": {"content": "old prompt"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Bash", "input": {}}]}},
            {"type": "user", "message": {"content": "new prompt"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "mcp__figma__get_design_context", "input": {}},
                {"type": "tool_use", "name": "Skill", "input": {"skill": "pdf"}},
            ]}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text("\n".join(json.dumps(x) for x in lines))
            used = tools_used_for_latest_prompt(path)
            names = sorted(u["name"] for u in used)
            self.assertEqual(names, ["figma", "pdf"])
            self.assertNotIn("Bash", names)

    def test_meta_entries_do_not_start_a_new_prompt(self):
        # Shape seen in a real Claude Code transcript: skill instructions
        # arrive as a user entry with isMeta=True in the middle of a turn.
        lines = [
            {"type": "user", "message": {"content": "make a pdf report"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": "pdf"}}]}},
            {"type": "user", "isMeta": True,
             "message": {"content": [{"type": "text", "text": "# PDF skill instructions"}]}},
            {"type": "user", "message": {"content": "<local-command-stdout>ok</local-command-stdout>"}},
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "mcp__notion__notion-search", "input": {}}]}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "t.jsonl"
            path.write_text("\n".join(json.dumps(x) for x in lines))
            names = sorted(u["name"] for u in tools_used_for_latest_prompt(path))
            self.assertEqual(names, ["notion", "pdf"])

    def test_comparison_marks_followed_and_missed(self):
        recs = recommend("make a pdf and check the figma design", set())
        used = [{"kind": "connector", "name": "figma", "detail": "get_design_context", "calls": 1}]
        comp = report.compare(recs, used)
        self.assertIn("Figma connector", comp["followed"])
        self.assertIn("PDF skill", comp["not_followed"])



class HookTests(unittest.TestCase):
    def test_pre_hook_prints_system_message_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".git").mkdir()
            payload = json.dumps({"prompt": "review this pull request", "cwd": tmp,
                                  "session_id": "s1"})
            out = io.StringIO()
            with mock.patch.dict(os.environ, {}, clear=False), \
                    mock.patch("sys.stdin", io.StringIO(payload)), redirect_stdout(out):
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
                code = cli.main(["hook", "pre"])
            self.assertEqual(code, 0)
            message = json.loads(out.getvalue())["systemMessage"]
            self.assertIn("Code review skill", message)
            self.assertTrue((Path(tmp) / ".advisor" / "state" / "s1.json").exists())

    def test_hook_never_fails_on_bad_input(self):
        with mock.patch("sys.stdin", io.StringIO("not json")), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["hook", "post"]), 0)


def _write_jsonl(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(e) for e in entries) + "\n")


def _assistant(*tool_names: str, stop: str = "tool_use", **extra) -> dict:
    return {"type": "assistant", **extra, "message": {
        "stop_reason": stop,
        "content": [{"type": "tool_use", "name": n, "input": {}} for n in tool_names]}}


class ReviewFixTests(unittest.TestCase):
    """One test per code-review finding that was fixed."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".git").mkdir()
        self.env = mock.patch.dict(os.environ, {}, clear=False)
        self.env.start()
        os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    # 1. Claude Code's own tools are not plugins, connectors or skills
    def test_claude_code_tools_are_built_in(self):
        for name in ("Agent", "WrapUp", "AskUserQuestion", "ToolSearch"):
            self.assertEqual(classify(name, {})["kind"], "built-in")
        used = [{"kind": "built-in", "name": "Agent", "detail": "", "calls": 1}]
        text = report.terminal_post(report.compare([], used), used)
        self.assertIn("No plugins, connectors or skills were used.", text)

    # 2. Python older than 3.11 has no tomllib
    def test_scan_works_without_tomllib(self):
        (self.root / "pyproject.toml").write_text('[project]\ndependencies = ["rich"]\n')
        with mock.patch.object(scanner, "tomllib", None):
            info = scan_project(self.root)
        self.assertIn("Python", info["stack"])

    # 3. The project is the folder around cwd, not cwd itself
    def test_project_root_from_subfolder(self):
        sub = self.root / "frontend" / "src"
        sub.mkdir(parents=True)
        (self.root / "frontend" / "package.json").write_text("{}")
        self.assertEqual(cli.find_project_root(str(sub)), str(self.root.resolve()))

    def test_project_root_prefers_claude_project_dir(self):
        sub = self.root / "a"
        sub.mkdir()
        os.environ["CLAUDE_PROJECT_DIR"] = str(sub)
        self.assertEqual(cli.find_project_root(str(sub)), str(sub.resolve()))

    # 4. A skill started with "/name" counts as used
    def test_slash_command_skill_counted(self):
        path = self.root / "t.jsonl"
        _write_jsonl(path, [
            {"type": "user", "promptId": "p1", "turnPromptId": "p1", "message": {
                "content": "<command-message>code-review</command-message>\n"
                           "<command-name>/code-review</command-name>"}},
            {"type": "user", "isMeta": True, "promptId": "p1",
             "message": {"content": "# Code review skill"}},
            _assistant(stop="end_turn"),
        ])
        used = tools_used_for_latest_prompt(path)
        self.assertEqual([(u["kind"], u["name"]) for u in used], [("skill", "code-review")])
        recs = recommend("review this code", set())
        self.assertIn("Code review skill", report.compare(recs, used)["followed"])

    # 5. Tools used by subagents are counted
    def test_subagent_tools_counted(self):
        # Real shape: in a subagent file only user entries carry the parent's
        # promptId; assistant entries (the tool calls) only have a timestamp.
        path = self.root / "session1.jsonl"
        _write_jsonl(path, [
            {"type": "user", "promptId": "p1", "turnPromptId": "p1",
             "timestamp": "2026-01-02T10:00:00.000Z", "message": {"content": "research this"}},
            _assistant("Agent", timestamp="2026-01-02T10:00:01.000Z"),
            _assistant(stop="end_turn", timestamp="2026-01-02T10:00:09.000Z"),
        ])
        _write_jsonl(self.root / "session1" / "subagents" / "agent-a.jsonl", [
            {"type": "user", "promptId": "old", "timestamp": "2026-01-01T09:00:00.000Z",
             "message": {"content": "older task"}},
            _assistant("mcp__notion__notion-search", timestamp="2026-01-01T09:00:01.000Z"),
            {"type": "user", "promptId": "p1", "timestamp": "2026-01-02T10:00:02.000Z",
             "message": {"content": "task"}},
            _assistant("mcp__firecrawl__firecrawl_search", timestamp="2026-01-02T10:00:03.000Z"),
        ])
        names = sorted(u["name"] for u in tools_used_for_latest_prompt(path))
        self.assertEqual(names, ["Agent", "firecrawl"])

    # 6. Each session keeps its own saved recommendation
    def test_sessions_do_not_share_state(self):
        project = str(self.root)
        cli.run_pre("make a pdf", project, session_id="A")
        cli.run_pre("review this pull request", project, session_id="B")
        transcript = self.root / "a.jsonl"
        _write_jsonl(transcript, [{"type": "user", "message": {"content": "make a pdf"}},
                                  _assistant(stop="end_turn")])
        cli.run_post(str(transcript), project, session_id="A")
        report_text = sorted((self.root / ".advisor" / "reports").glob("*-post.md"))[-1].read_text()
        self.assertIn("make a pdf", report_text)
        self.assertIn("PDF skill", report_text)
        self.assertNotIn("Code review skill", report_text)

    def test_empty_prompt_clears_previous_recommendation(self):
        def hook(stage, payload):
            with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), \
                    redirect_stdout(io.StringIO()):
                cli.main(["hook", stage])
        base = {"cwd": str(self.root), "session_id": "s"}
        hook("pre", {**base, "prompt": "make a pdf"})
        hook("pre", {**base, "prompt": ""})  # e.g. an image-only prompt
        state = json.loads((self.root / ".advisor" / "state" / "s.json").read_text())
        self.assertEqual(state["recommended"], [])

    # 7. Matching uses exact names, not text found in tool details
    def test_run_skill_not_matched_by_connector_detail(self):
        recs = recommend("run the app and match the figma design", set())
        used = [{"kind": "connector", "name": "Figma", "detail": "weave_run_tool", "calls": 1}]
        comp = report.compare(recs, used)
        self.assertIn("Figma connector", comp["followed"])
        self.assertIn("Run skill", comp["not_followed"])

    # 8. Plural words match
    def test_plural_keywords_match(self):
        names = [r["name"] for r in recommend("add sales charts to the dashboards", set())]
        self.assertIn("Data visualization skill", names)
        names = [r["name"] for r in recommend("list the repositories", set())]
        self.assertIn("GitHub connector", names)

    # 9. Reports are kept out of Git
    def test_advisor_folder_is_gitignored(self):
        cli.run_pre("make a pdf", str(self.root))
        self.assertIn("*", (self.root / ".advisor" / ".gitignore").read_text().splitlines())

    # 10. Odd config shapes do not crash the scan
    def test_scan_survives_odd_config_shapes(self):
        (self.root / "package.json").write_text('{"dependencies": null, "devDependencies": []}')
        (self.root / ".mcp.json").write_text('{"mcpServers": [{"name": "x"}]}')
        (self.root / "pyproject.toml").write_text('project = "not a table"\n')
        info = scan_project(self.root)
        self.assertEqual(info["dependencies"], [])
        self.assertEqual(info["mcp_servers"], [])

    # 11. The Stop hook waits for a transcript that is still being written
    def test_waits_for_late_transcript_entry(self):
        path = self.root / "t.jsonl"
        _write_jsonl(path, [
            {"type": "user", "promptId": "p1", "turnPromptId": "p1",
             "message": {"content": "search notion"}},
            _assistant("mcp__notion__notion-search"),  # ends on a tool call
        ])

        def finish_turn():
            with path.open("a") as f:
                f.write(json.dumps(_assistant("mcp__github__get_me", stop="end_turn")) + "\n")

        timer = threading.Timer(0.3, finish_turn)
        timer.start()
        try:
            names = sorted(u["name"] for u in
                           tools_used_for_latest_prompt(path, "p1", wait_seconds=3))
        finally:
            timer.join()
        self.assertEqual(names, ["github", "notion"])

    # 12. A message sent mid-turn does not hide the turn's earlier tools
    def test_mid_turn_message_keeps_earlier_tools(self):
        path = self.root / "t.jsonl"
        _write_jsonl(path, [
            {"type": "user", "promptId": "p1", "turnPromptId": "p1",
             "message": {"content": "review the PR"}},
            _assistant("mcp__github__get_pull_request"),
            {"type": "user", "promptId": "p2", "turnPromptId": "p2",
             "message": {"content": "also check the tests"}},
            _assistant("mcp__notion__notion-search", stop="end_turn"),
        ])
        names = sorted(u["name"] for u in tools_used_for_latest_prompt(path, "p1"))
        self.assertEqual(names, ["github", "notion"])

    def test_tool_result_with_text_is_not_a_prompt(self):
        path = self.root / "t.jsonl"
        _write_jsonl(path, [
            {"type": "user", "message": {"content": "review the PR"}},
            _assistant("mcp__github__get_pull_request"),
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "x", "content": "ok"},
                {"type": "text", "text": "extra note"}]}},
            _assistant(stop="end_turn"),
        ])
        names = [u["name"] for u in tools_used_for_latest_prompt(path)]
        self.assertEqual(names, ["github"])

    # 13. The task is read from stdin, untouched by any shell
    def test_analyze_reads_task_from_stdin(self):
        task = 'fix the "login" bug $(whoami) `id`'
        with mock.patch("sys.stdin", io.StringIO(task + "\n")), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["analyze", "--stdin", "--path", str(self.root)]), 0)
        state = json.loads((self.root / ".advisor" / "state" / "cli.json").read_text())
        self.assertEqual(state["prompt"], task)


if __name__ == "__main__":
    unittest.main()
