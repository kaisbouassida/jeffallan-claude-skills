"""ir-12: intake's goal prompt finishes on the checklist alone, through `<finish>`."""

from __future__ import annotations

from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
GOAL = ROOT / "plugin/references/intake/goal-prompt.md"


def test_intake_goal_prompt_finishes_on_the_checklist() -> None:
    text = GOAL.read_text(encoding="utf-8")
    template = text.split("## Template", 1)[1].split("## Filling it", 1)[0]
    assert "<finish>" in template and "</finish>" in template
    assert "<done_when>" not in text

    kickoffs = [x for x in text.splitlines() if re.search(r"[\"']/goal ", x)]
    assert len(kickoffs) == 1, kickoffs
    kickoff = kickoffs[0]
    for part in ("docs/intake-checklist.md", "check:final", "Nothing else decides the stop"):
        assert part in kickoff, part
    sentences = re.split(r"(?<=[.!?])\s+", kickoff)
    checklist = next(s for s in sentences if "docs/intake-checklist.md" in s)
    assert "condition" not in checklist and "evidence" not in checklist, checklist
    assert "A blocked item is a normal finish: it needs no BLOCKED: line." in kickoff
    assert "`human-voice: no changes`" in kickoff
