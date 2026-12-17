---
description: Scan the current project and recommend Claude Code plugins, connectors and skills for a task, or show the latest Tool Advisor reports. Use when the user asks which tools fit their project or task.
---

Run the Tool Advisor for the current project and show the result to the user.

Task given by the user: $ARGUMENTS

1. If a task is given above, pass it on standard input with a quoted heredoc, exactly as below. Never put the task inside quotes on the command line: quotes, `$`, or backticks in it would break the command or be run by the shell.

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/bin/tool-advisor" analyze --stdin <<'TOOL_ADVISOR_TASK_END'
   <the task, copied exactly>
   TOOL_ADVISOR_TASK_END
   ```

   If no task is given, run:

   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/bin/tool-advisor" scan
   ```

2. Show the terminal output to the user as it is. Do not invent recommendations that the tool did not print.
3. Tell the user the path of the Markdown report if one was saved. Reports are in `.advisor/reports/` in the project.
