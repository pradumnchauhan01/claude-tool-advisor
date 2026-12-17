"""Scores catalog items against a prompt and the project context."""

from __future__ import annotations

import re

from advisor.catalog import CATALOG


def _keyword_pattern(keyword: str) -> str:
    """Whole-word pattern that also accepts the plural.

    "chart" matches "charts", "repository" matches "repositories", but "pr"
    still does not match "project".
    """
    if keyword.endswith("y") and len(keyword) > 2:
        word = re.escape(keyword[:-1]) + r"(?:y|ies)"
    else:
        word = re.escape(keyword) + r"(?:e?s)?"
    return r"(?<![a-z0-9])" + word + r"(?![a-z0-9])"


def _prompt_hits(prompt: str, keywords: list[str]) -> list[str]:
    lowered = prompt.lower()
    return [k for k in keywords if re.search(_keyword_pattern(k), lowered)]


def recommend(prompt: str, project_keywords: set[str], limit: int = 5) -> list[dict]:
    """Return the best-matching catalog items, highest score first.

    An item is recommended only when the prompt itself matches it, so the
    project alone never adds tools the prompt does not need. Score = 2 points
    per prompt keyword found + 1 point per project keyword that overlaps the
    item's keywords (project matches only change the ranking).
    """
    results = []
    for item in CATALOG:
        prompt_hits = _prompt_hits(prompt, item["keywords"])
        project_hits = sorted(
            {k for k in item["keywords"] if " " not in k} & project_keywords
        )
        if not prompt_hits:
            continue
        score = 2 * len(prompt_hits) + len(project_hits)
        results.append({
            "name": item["name"],
            "kind": item["kind"],
            "why": item["why"],
            "tools": item["tools"],
            "score": score,
            "matched_in_prompt": prompt_hits,
            "matched_in_project": project_hits,
        })
    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]
