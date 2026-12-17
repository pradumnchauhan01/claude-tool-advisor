# Claude Tool Advisor

**A Claude Code plugin that tells you which plugins, connectors and skills fit your prompt before Claude answers, and which ones Claude really used after it finishes.**

![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-orange)

<!-- DRAFT: "Why I built it" and "What I learned" were drafted for you. Rewrite them in your own words before you publish. -->

## Why I built it

I'm learning AI agents and Claude Code from the basics. Claude Code can use plugins, connectors (MCP servers) and skills, but while working I could not easily see which ones it used for a prompt, or which ones I should install for my project.

So I built a small advisor that answers two questions for every prompt:

1. **Before Claude answers:** which tools would help this prompt, given what my project is built with?
2. **After Claude finishes:** which tools were really used, and which recommendations were not followed?

## How it works

```mermaid
flowchart LR
    P["Your prompt"] --> H1["UserPromptSubmit hook"]
    H1 --> S["Scan project files"]
    S --> R["Recommend tools"]
    R --> M1["Message + report (before)"]
    P --> C["Claude answers and calls tools"]
    C --> H2["Stop hook"]
    H2 --> T["Read transcript and subagent transcripts"]
    T --> X["Compare with recommendations"]
    X --> M2["Message + report (after)"]
```

- **Before:** the advisor reads your project files (`package.json`, `pyproject.toml`, `requirements.txt`, `README.md`, `.mcp.json`, `.claude/`), matches your prompt against a catalog of tools, and shows the best matches.
- **After:** it reads the Claude Code transcript for that prompt, lists every connector and skill Claude called, and compares them with the recommendations.

### Project structure

```
claude-tool-advisor/
├── .claude-plugin/
│   ├── plugin.json         # plugin name and version for Claude Code
│   └── marketplace.json    # lets people install the plugin from this repo
├── hooks/hooks.json        # runs the advisor before and after each prompt
├── skills/advise/SKILL.md  # the /tool-advisor:advise command
├── bin/tool-advisor        # starts the Python code from the plugin folder
├── src/advisor/
│   ├── scanner.py          # reads the project files
│   ├── catalog.py          # the list of tools it can recommend (plain data)
│   ├── recommender.py      # scores catalog tools against the prompt
│   ├── tracker.py          # reads transcripts and finds the tools used
│   ├── report.py           # messages, Markdown reports, recommended vs used
│   └── cli.py              # commands and hook entry points
├── tests/test_advisor.py   # 30 unit tests
├── examples/               # real reports from real Claude Code sessions
├── requirements.txt        # empty on purpose: standard library only
├── pyproject.toml          # package details, so `pip install .` also works
├── .gitignore              # keeps caches, reports and any .env file out of Git
└── LICENSE                 # MIT
```

## Setup

**Requirements:**

- Claude Code
- Python 3.9 or newer, available as `python3` (tested on 3.9 and 3.13)
- No Python packages: the advisor uses only the standard library. On Python 3.9 and 3.10, dependencies in a project's `pyproject.toml` are skipped, because reading TOML needs Python 3.11.

**Try it locally**, for one session, without installing:

```bash
git clone https://github.com/YOUR-GITHUB-USERNAME/claude-tool-advisor.git
claude --plugin-dir ./claude-tool-advisor
```

**Install it from GitHub** inside Claude Code:

```
/plugin install tool-advisor --marketplace YOUR-GITHUB-USERNAME/claude-tool-advisor
```

Or in two steps:

```
/plugin marketplace add YOUR-GITHUB-USERNAME/claude-tool-advisor
/plugin install tool-advisor@tool-advisor-marketplace
```

**Use it.** Once the plugin is on, it runs by itself on every prompt. You can also ask it directly:

```
/tool-advisor:advise                                   # summarise this project
/tool-advisor:advise add sales charts to the dashboard # recommend tools for a task
```

Reports are saved in `.advisor/reports/` inside your project. The advisor puts a `.gitignore` in `.advisor/`, so your prompts are never committed.

## Example output

<!-- SCREENSHOT: take one in Claude Code with the plugin on, save it as docs/screenshot.png, and replace this comment with: ![Tool Advisor in Claude Code](docs/screenshot.png) -->

From a real session in a small React dashboard project ([all files in `examples/`](examples/)):

```
/tool-advisor:advise add sales charts to the dashboard and track bugs in GitHub issues
```

Shown when the prompt is sent:

```
Tool Advisor | project: shop-dashboard
Stack: Node.js
Prompt: "/tool-advisor:advise add sales charts to the dashboard an..."
  - [skill] Data visualization skill: Produces clear, consistent charts and dashboards.
  - [connector] GitHub connector: Lets Claude read issues, pull requests and repository files directly.
  - [skill] Code review skill: Runs a structured review of the current diff for correctness bugs.
Full report: .advisor/reports/20261217-121508-pre.md
```

Shown when Claude finishes:

```
Tool Advisor | tools used for this prompt
  - plugin skill: advise (1 call(s))
Recommended but not used: Data visualization skill, GitHub connector, Code review skill
Full report: .advisor/reports/20261217-121511-post.md
```

The data visualization skill ranks first because the project's own README mentions a dashboard and charts. The full [before](examples/2-advise-skill/pre-report.md) and [after](examples/2-advise-skill/post-report.md) reports have a table for each step.

## What I learned

- **Claude Code hooks.** `UserPromptSubmit` and `Stop` hooks get JSON on standard input. A hook's normal output goes to Claude, not to the user, so the advisor prints JSON with `systemMessage` to show its messages.
- **How transcripts work.** Claude Code saves each session as JSON Lines. Each prompt has a `promptId`, and subagents write their own transcript files, so counting tools correctly meant reading both.
- **How tools are named.** MCP connector tools are named `mcp__<server>__<tool>`, and skills are called through a `Skill` tool or typed as `/name`.
- **Packaging a plugin.** I learned how to package and check a plugin (`plugin.json`, `hooks.json`, a skill, `claude plugin validate`) and how to make it installable from GitHub with a marketplace file.
- **Testing and review.** Each part has unit tests, and I also tested the plugin in real Claude Code sessions. A code review found 13 bugs, such as a crash on Python 3.9 and reports landing in the wrong folder after `cd`. I fixed each one and added a test for it.
- **Working with an AI assistant.** I built this with help from Claude Code. I reviewed, ran and tested every part, and the commit history shows the steps.

### Future improvements

- Learn from real usage instead of keyword matching
- Read installed plugins and connectors from the Claude Code configuration
- A quiet mode, and an option to pass recommendations to Claude itself
- Windows support (the hooks call `python3`)
- A screenshot and a short demo recording

## Design choices

- **Recommended and used are kept apart.** A recommendation counts as "used" only when the same skill (by exact name) or connector (by MCP server name) was really called. Claude Code's own tools (Read, Bash, Agent, ...) are never counted as plugins.
- **The prompt decides, the project ranks.** A tool is recommended only when the prompt matches it. Project files only change the order, so a dashboard project does not get chart tools for "fix this typo".
- **One prompt at a time.** The turn is found by the `prompt_id` that Claude Code gives the hooks, so skill instructions or a message you send while Claude works do not cut the turn short. Skills you start with `/name`, and tools used by subagents, are counted too.
- **One project folder.** The project is `CLAUDE_PROJECT_DIR`, or else the nearest folder above with `.git` or a project file, so `cd` into a subfolder does not split reports.
- **One saved recommendation per session**, in `.advisor/state/`, so two sessions in the same project do not mix up their reports.
- **Waits for the transcript.** If the transcript still ends on a tool call when Claude stops, the Stop hook waits up to 5 seconds for it to catch up.
- **Hooks never block Claude.** They always exit 0, and errors become a short message.

## Command line (without Claude Code)

```bash
python3 bin/tool-advisor scan --path /path/to/project
python3 bin/tool-advisor analyze "Review this pull request" --path /path/to/project
echo 'Text with "quotes" or $signs' | python3 bin/tool-advisor analyze --stdin --path /path/to/project
python3 bin/tool-advisor usage --transcript /path/to/transcript.jsonl --path /path/to/project
```

## Development

```bash
PYTHONPATH=src python3 -m unittest discover -s tests   # run the 30 tests
claude plugin validate .                               # check the plugin files
```

## Known limitations

- Recommendations come from keyword matching against a hand-written catalog. For example, "review" suggests the code review skill even for a spelling check ([example](examples/1-spelling-check/)).
- The advisor cannot tell whether a connector or plugin is installed. It only knows what was called.
- Each prompt shows two messages. There is no setting to turn them off yet.
- On Windows, `python3` may not exist. The hooks call `python3`.
- The Stop hook reads transcripts in the format Claude Code writes them today. A change to that format may need an update here.

## Security

- The advisor only reads project files and transcript files on your machine. It sends nothing over the network and needs no API keys.
- Reports can contain prompt text. The `.advisor/` folder gets its own `.gitignore`, so Git ignores it. Review reports before sharing them.
- The `/tool-advisor:advise` skill passes your task through a quoted heredoc, so quotes, `$` or backticks in it are never run by the shell.

## Contributing

Ideas and catalog entries are welcome. Add an entry to `src/advisor/catalog.py`, add a test in `tests/test_advisor.py`, and run the tests.

## License

[MIT](LICENSE)
