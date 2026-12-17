# Example output

These reports come from real Claude Code sessions (Claude Code 2.1.351) with the plugin loaded through `claude -p "<prompt>" --plugin-dir <this repo>`. Nothing in them was edited except the folder paths, which were shortened.

The sample project was a small folder called `shop-dashboard`, containing:

- a `package.json` that lists `react` and `chart.js`
- a `README.md` describing "A React dashboard that shows daily sales charts"

## 1. Spelling check: a recommendation that was not needed

Prompt: *"Review the README.md in this project for spelling mistakes and list any you find. Do not edit files."*

| File | What it shows |
| --- | --- |
| [terminal-output.txt](1-spelling-check/terminal-output.txt) | The two messages shown in Claude Code |
| [pre-report.md](1-spelling-check/pre-report.md) | Recommendations before Claude answered |
| [post-report.md](1-spelling-check/post-report.md) | Tools really used, and the comparison |

The word "review" made the advisor suggest the code review skill, which a spelling check does not need. Claude read the file with its built-in Read tool, and the after-answer report correctly lists the skill as "recommended but not used". This is the keyword-matching limit described in the main README.

## 2. The `/tool-advisor:advise` skill

Prompt: *"/tool-advisor:advise add sales charts to the dashboard and track bugs in GitHub issues"*

| File | What it shows |
| --- | --- |
| [terminal-output.txt](2-advise-skill/terminal-output.txt) | The two messages shown in Claude Code |
| [pre-report.md](2-advise-skill/pre-report.md) | Recommendations: data visualization skill, GitHub connector, code review skill |
| [post-report.md](2-advise-skill/post-report.md) | The `advise` skill itself counted as a used plugin skill |

The project's README mentions a dashboard and charts, so the data visualization skill ranks first. Nothing was built in this run, so the after-answer report lists all three recommendations as not used. Claude only ran the advisor.
