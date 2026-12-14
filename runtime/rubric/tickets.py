"""Ticket checks in git: each ticket's status from the plan's Completion Status table, the `Ticket:` commit a Done
ticket needs, and the changed files the plan never mentions."""

from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
import re

from rubric import plan, settings
from rubric.gitutil import git, git_paths, top
from rubric.result import FAILED, NOT_MEASURED, PASSED, Check, Context, Result

PASSES_WITHOUT_COMMIT = (plan.BLOCKED, "Already done")
FILE_LABELS = ("Files", "RED files")


def _committed_plan(cwd: Path, spec: str) -> tuple[Path, str]:
    """The plan's path and text as committed at HEAD: an uncommitted edit must not change what the checks see."""
    path = plan.plan_path(cwd, spec, "HEAD")
    rel = path.relative_to(top(cwd)).as_posix()
    return path, git(cwd, "show", f"HEAD:{rel}")


def _planned(sections: dict[str, dict[str, str]]) -> list[str] | None:
    """Every path or glob on a ticket's Files: and RED files: lines, or None when no ticket has a Files: line."""
    if not any("Files" in section for section in sections.values()):
        return None
    return [
        entry
        for section in sections.values()
        for label in FILE_LABELS
        for entry in (part.strip(" `") for part in section.get(label, "").split(","))
        if entry and entry != "none"
    ]


def ticket_commits(cwd: Path, ticket: str, base: str) -> list[str]:
    """Commits in base..HEAD, oldest first, whose message has the line `Ticket: <ticket>`.

    A line match, not git's trailer parser: a Co-Authored-By paragraph after a blank line hides the trailers above it.
    """
    line = re.compile(rf"(?m)^Ticket: {re.escape(ticket)}\s*$")
    log = git(cwd, "log", "--reverse", "--format=%H%x00%B%x01", f"{base}..HEAD")
    entries = (entry.strip().split("\0", 1) for entry in log.split("\x01") if entry.strip())
    return [sha for sha, body in entries if line.search(body)]


def status_check(cwd: Path, spec: str, base: str) -> Result:
    """Gating: every ticket Done with a `Ticket:` commit since `base`, Blocked, or Already done."""
    path, text = _committed_plan(cwd, spec)
    items = plan.status_problems(text)
    for ticket, cells in plan.status_rows_text(text).items():
        state = cells[1] if len(cells) > 1 else ""
        if state.startswith(PASSES_WITHOUT_COMMIT):
            continue
        if state != plan.DONE:
            items.append(f"{ticket}: {state or 'no status'}")
        elif not ticket_commits(cwd, ticket, base):
            items.append(f"{ticket}: Done, but no commit since the base has a `Ticket: {ticket}` line")
    command = f"rubric check: {path.relative_to(top(cwd)).as_posix()} against {base[:12]}"
    if items:
        return status.result(FAILED, f"{len(items)} ticket(s) not Done or Blocked with a commit", command, 1, items)
    return status.result(PASSED, "every ticket Done with a commit, or Blocked", command, 0)


def outside_plan(cwd: Path, spec: str, base: str) -> Result:
    """Shown: files changed since `base` that the plan never mentions, the spec's own folder aside."""
    folder = settings.spec_dir(cwd, spec, "HEAD")
    path, text = _committed_plan(cwd, spec)
    prefix = folder.relative_to(top(cwd)).as_posix() + "/"
    changed = git_paths(cwd, "diff", "--name-only", "--no-renames", base, "HEAD")
    planned = _planned(plan.sections(path, text))
    if planned is None:
        # shortcut: substring match, for a plan written before Files: lines; drop when no such plan is in progress
        items = [p for p in changed if not p.startswith(prefix) and p not in text]
    else:  # fnmatchcase's * spans folders, so `src/*` covers src/a/b.py
        items = [p for p in changed if not p.startswith(prefix) and not any(fnmatchcase(p, g) for g in planned)]
    command = f"git diff --name-only --no-renames {base[:12]} HEAD"
    if items:
        return outside.result(FAILED, f"{len(items)} changed file(s) the plan never mentions", command, 0, items)
    return outside.result(PASSED, "every changed file is in the plan", command, 0)


def _spec(ctx: Context, check: Check, fn) -> Result:
    spec = ctx.options.get("spec")
    if not spec:
        return check.result(NOT_MEASURED, "no spec: pass --spec, or run on its spec/<name> branch")
    return fn(ctx.cwd, spec, ctx.base)


status = Check("ticket-status", True, lambda ctx, c: _spec(ctx, c, status_check))
outside = Check("outside-plan", False, lambda ctx, c: _spec(ctx, c, outside_plan))
