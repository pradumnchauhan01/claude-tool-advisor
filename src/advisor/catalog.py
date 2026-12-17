"""A small, editable list of plugins, connectors and skills to recommend.

Fields:
  name      what to show the user
  kind      "connector", "skill" or "plugin"
  keywords  words or phrases in a prompt that suggest this tool
  tools     how to recognise the tool when Claude really uses it, to check
            whether a recommendation was followed:
              connector -> text found in the MCP server name ("github")
              skill     -> the exact skill name ("code-review")
  why       one-line reason shown in the report

Extend this list freely. It is plain data, so it is a good first
contribution to learn from.
"""

CATALOG: list[dict] = [
    {
        "name": "GitHub connector",
        "kind": "connector",
        "keywords": ["github", "pull request", "pr", "issue", "repository", "repo", "commit"],
        "tools": ["github"],
        "why": "Lets Claude read issues, pull requests and repository files directly.",
    },
    {
        "name": "Firecrawl web tools",
        "kind": "connector",
        "keywords": ["website", "web page", "scrape", "search the web", "docs", "documentation", "url"],
        "tools": ["firecrawl"],
        "why": "Reads live web pages and documentation instead of relying on memory.",
    },
    {
        "name": "Figma connector",
        "kind": "connector",
        "keywords": ["figma", "design", "mockup", "ui", "screen", "component"],
        "tools": ["figma"],
        "why": "Connects UI work to the actual design file.",
    },
    {
        "name": "Notion connector",
        "kind": "connector",
        "keywords": ["notion", "notes", "wiki", "spec", "meeting notes"],
        "tools": ["notion"],
        "why": "Gives Claude the team notes and specs stored in Notion.",
    },
    {
        "name": "Code review skill",
        "kind": "skill",
        "keywords": ["review", "code review", "bugs", "pull request review"],
        "tools": ["code-review"],
        "why": "Runs a structured review of the current diff for correctness bugs.",
    },
    {
        "name": "Security review skill",
        "kind": "skill",
        "keywords": ["security", "vulnerability", "auth", "secrets", "injection"],
        "tools": ["security-review"],
        "why": "Checks pending changes for security problems before they ship.",
    },
    {
        "name": "Simplify skill",
        "kind": "skill",
        "keywords": ["refactor", "cleanup", "simplify", "clean up", "duplicate"],
        "tools": ["simplify"],
        "why": "Finds reuse and simplification opportunities in changed code.",
    },
    {
        "name": "Run skill",
        "kind": "skill",
        "keywords": ["run the app", "start the app", "screenshot", "launch", "try it"],
        "tools": ["run"],
        "why": "Starts the project and checks the change in the real running app.",
    },
    {
        "name": "Claude API skill",
        "kind": "skill",
        "keywords": ["anthropic", "claude api", "llm", "messages api", "tool use", "prompt caching"],
        "tools": ["claude-api"],
        "why": "Gives current model IDs, SDK usage and API reference for Claude apps.",
    },
    {
        "name": "PDF skill",
        "kind": "skill",
        "keywords": ["pdf"],
        "tools": ["pdf"],
        "why": "Reads, merges, splits and fills PDF files reliably.",
    },
    {
        "name": "Spreadsheet skill",
        "kind": "skill",
        "keywords": ["excel", "xlsx", "spreadsheet", "csv"],
        "tools": ["xlsx"],
        "why": "Creates and edits spreadsheets with formulas and formatting.",
    },
    {
        "name": "Data visualization skill",
        "kind": "skill",
        "keywords": ["chart", "graph", "dashboard", "plot", "visualize"],
        "tools": ["dataviz"],
        "why": "Produces clear, consistent charts and dashboards.",
    },
]
