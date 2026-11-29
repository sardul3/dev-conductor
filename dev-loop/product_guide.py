"""File a product pack as one Jira epic and ordered child stories.

The interview lives in the product-guide skill. This module checks the pack
and creates the issues. It does not start the build loop.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from jira_client import jira_request

PACK_FILES = ("problem.md", "prd.md", "plan.md", "decisions.md", "stories.md")
PRD_HEADINGS = (
    "Problem",
    "Users",
    "Non-users",
    "Outcome",
    "Success",
    "Now",
    "Next",
    "Never",
    "Risks",
    "Assumptions",
)
FORBIDDEN_HEADING = re.compile(
    r"(?im)^#{1,6}[ \t]+(architecture|implementation|schema|data model|tech stack)[ \t]*$"
)
CODE_FENCE = re.compile(r"```")
SOURCE_PATH = re.compile(
    r"(?<![\w.-])[\w.-]+(?:/[\w.-]+)*\.(?:py|tsx|ts|js|java|go)\b",
    re.IGNORECASE,
)
STORY_HEADING = re.compile(r"^##\s+(\d+)\.\s+(\S.*?)\s*$")
PRIORITIES = {"must", "should", "later"}


class PackError(RuntimeError):
    pass


@dataclass
class Story:
    rank: int
    title: str
    priority: str
    deadline: str
    outcome: str
    acceptance: list[str]
    out_of_scope: list[str]

    def description(self) -> str:
        acceptance = "\n".join(f"- {line}" for line in self.acceptance)
        scope = "\n".join(f"- {line}" for line in self.out_of_scope) or "- none"
        return (
            f"Outcome: {self.outcome}\n\n"
            f"Acceptance:\n{acceptance}\n\n"
            f"Out of scope:\n{scope}\n\n"
            f"Priority: {self.priority}\n"
            f"Deadline: {self.deadline}\n"
        )


def text_to_adf(text: str) -> dict[str, Any]:
    blocks = [block.strip() for block in re.split(r"\n\s*\n", text.strip()) if block.strip()]
    if not blocks:
        blocks = ["(empty)"]
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": block}]}
            for block in blocks
        ],
    }


def language_problems(name: str, text: str) -> list[str]:
    found: list[str] = []
    if CODE_FENCE.search(text):
        found.append(f"{name} contains a code fence")
    if SOURCE_PATH.search(text):
        found.append(f"{name} contains a source path")
    if FORBIDDEN_HEADING.search(text):
        found.append(f"{name} contains an architecture heading")
    return found


def prd_title_and_sections(text: str) -> tuple[str, dict[str, str]]:
    lines = text.splitlines()
    start = 0
    while start < len(lines) and not lines[start].strip():
        start += 1
    if start >= len(lines):
        return "", {}
    title_match = re.match(r"^#\s+([^#].*?)\s*$", lines[start].strip())
    if not title_match:
        return "", {}
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if current is not None:
            sections[current] = "\n".join(buf).strip()

    for line in lines[start + 1 :]:
        heading = re.match(r"^##\s+(.+?)\s*$", line.strip())
        if heading:
            flush()
            current = heading.group(1).strip()
            buf = []
        else:
            buf.append(line)
    flush()
    return title_match.group(1).strip(), sections


def _bullets(body: str) -> list[str]:
    return [line[1:].strip() for line in body.splitlines() if line.strip().startswith("- ")]


def _deadline_ok(value: str) -> bool:
    if value == "none":
        return True
    try:
        datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return False
    return True


def parse_stories(text: str) -> tuple[list[Story], list[str]]:
    problems: list[str] = []
    parts = re.split(r"(?m)^(?=##\s+\d+\.\s+)", text)
    preamble = parts[0]
    if re.search(r"(?m)^(Priority|Deadline|Outcome|Acceptance|Out of scope):", preamble):
        problems.append("stories.md has a story field before the first ranked heading")
    stories: list[Story] = []
    for part in parts[1:]:
        lines = part.strip().splitlines()
        if not lines:
            continue
        heading = STORY_HEADING.match(lines[0].strip())
        if not heading:
            problems.append("stories.md has a heading that is not a rank and a title")
            continue
        fields: dict[str, str] = {}
        current: str | None = None
        buf: list[str] = []

        def flush() -> None:
            if current is not None:
                fields[current] = "\n".join(buf).strip()

        for line in lines[1:]:
            matched = re.match(r"^(Priority|Deadline|Outcome|Acceptance|Out of scope):\s*(.*)$", line.strip())
            if matched:
                flush()
                current = matched.group(1)
                buf = [matched.group(2)] if matched.group(2) else []
            else:
                buf.append(line)
        flush()
        rank = int(heading.group(1))
        title = heading.group(2).strip()
        priority = fields.get("Priority", "").strip()
        deadline = fields.get("Deadline", "").strip()
        outcome = fields.get("Outcome", "").strip()
        acceptance = _bullets(fields.get("Acceptance", ""))
        scope = _bullets(fields.get("Out of scope", ""))
        if priority not in PRIORITIES:
            problems.append(f"story {rank} priority must be must, should, or later")
        if not _deadline_ok(deadline):
            problems.append(f"story {rank} deadline must be YYYY-MM-DD or none")
        if not outcome:
            problems.append(f"story {rank} needs an outcome")
        if not acceptance:
            problems.append(f"story {rank} needs an acceptance line")
        if "Out of scope" not in fields:
            problems.append(f"story {rank} needs an out of scope line")
        stories.append(
            Story(
                rank=rank,
                title=title,
                priority=priority,
                deadline=deadline,
                outcome=outcome,
                acceptance=acceptance,
                out_of_scope=scope,
            )
        )
    ranks = [story.rank for story in stories]
    if not stories:
        problems.append("stories.md has no stories")
    elif ranks != list(range(1, len(stories) + 1)):
        problems.append("story ranks must start at 1 and increase by one")
    return stories, problems


def pack_problems(run: Path) -> list[str]:
    problems: list[str] = []
    approved = run / "PRODUCT_APPROVED"
    if not approved.is_file() or not approved.read_text(encoding="utf-8").strip():
        problems.append("PRODUCT_APPROVED is missing or blank")
    texts: dict[str, str] = {}
    for name in PACK_FILES:
        path = run / name
        if not path.is_file():
            problems.append(f"{name} is missing")
            continue
        texts[name] = path.read_text(encoding="utf-8")
        problems.extend(language_problems(name, texts[name]))
    if "prd.md" in texts:
        title, sections = prd_title_and_sections(texts["prd.md"])
        if not title:
            problems.append("prd.md needs a level-1 title")
        for heading in PRD_HEADINGS:
            if not sections.get(heading, "").strip():
                problems.append(f"prd.md is missing {heading}")
    if "stories.md" in texts:
        _stories, story_problems = parse_stories(texts["stories.md"])
        problems.extend(story_problems)
    return problems


def _create(
    *,
    base: str,
    email: str,
    token: str,
    project: str,
    issue_type: str,
    summary: str,
    description: str,
    label: str,
    parent: str = "",
    timeout: int,
    urlopen: Any,
) -> str:
    fields: dict[str, Any] = {
        "project": {"key": project},
        "summary": summary,
        "issuetype": {"name": issue_type},
        "labels": [label],
        "description": text_to_adf(description),
    }
    if parent:
        fields["parent"] = {"key": parent}
    data = jira_request(
        base,
        email,
        token,
        "/rest/api/3/issue",
        timeout=timeout,
        urlopen=urlopen,
        method="POST",
        payload={"fields": fields},
    )
    key = str((data or {}).get("key") or "").strip()
    if not key:
        raise PackError("Jira create returned no issue key")
    return key


def file_pack(
    run: Path,
    *,
    project: str,
    epic_type: str,
    story_type: str,
    label: str,
    base: str,
    email: str,
    token: str,
    timeout: int = 20,
    urlopen: Any = None,
) -> dict[str, Any]:
    run = Path(run)
    problems = pack_problems(run)
    if problems:
        raise PackError("; ".join(problems))
    if not str(project or "").strip():
        raise PackError("jira project is empty")
    title, _sections = prd_title_and_sections((run / "prd.md").read_text(encoding="utf-8"))
    stories, _story_problems = parse_stories((run / "stories.md").read_text(encoding="utf-8"))
    description = "\n\n".join((run / name).read_text(encoding="utf-8").strip() for name in PACK_FILES[:4])
    try:
        epic_key = _create(
            base=base,
            email=email,
            token=token,
            project=project,
            issue_type=epic_type,
            summary=title,
            description=description,
            label=label,
            timeout=timeout,
            urlopen=urlopen,
        )
    except PackError:
        raise
    except Exception as exc:
        raise PackError(f"epic was not created: {exc}") from exc
    result: dict[str, Any] = {"epic": epic_key, "epic_summary": title, "stories": []}
    _write_result(run, result)
    for story in stories:
        try:
            key = _create(
                base=base,
                email=email,
                token=token,
                project=project,
                issue_type=story_type,
                summary=f"{story.rank}. {story.title}",
                description=story.description(),
                label=label,
                parent=epic_key,
                timeout=timeout,
                urlopen=urlopen,
            )
        except Exception as exc:
            _write_result(run, result)
            raise PackError(f"epic {epic_key} created; stopped: {exc}") from exc
        result["stories"].append({"rank": story.rank, "key": key, "summary": f"{story.rank}. {story.title}"})
        _write_result(run, result)
    return result


def _write_result(run: Path, result: dict[str, Any]) -> None:
    (run / "jira.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
