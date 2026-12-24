"""Generate the Requirement Traceability Matrix ``docs/RTM.md`` from the test results (Prompt 16).

Inputs:
- ``reports/pytest_report.json``: written by ``scripts/run_tests.(sh|ps1)`` (pytest-json-report);
  each test carries ``metadata = {"atc": "ATC-XX", "fr": [...]}`` from the hook in
  ``backend/tests/conftest.py``;
- ``docs/design/fr_catalog.json``: the SRS FR catalog (in-scope + stretch FRs).

Rules:
- parametrized items are grouped by ATC ID; an ATC passes only if every item passes;
- exit 1 if an ATC ID is used by more than one test function, a test has no ``fr`` marker,
  an ``fr`` marker names an ID that is neither in the catalog nor a tag (INFRA, DEMO, M10),
  or a test never reached its call phase (no metadata);
- exit 2 if an input file is missing.

Usage: ``python scripts/generate_rtm.py [--report ...] [--catalog ...] [--out ...]``
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REPORT = REPO_ROOT / "reports" / "pytest_report.json"
DEFAULT_CATALOG = REPO_ROOT / "docs" / "design" / "fr_catalog.json"
DEFAULT_OUT = REPO_ROOT / "docs" / "RTM.md"

#: Total number of FRs in the SRS (Chapters 1-2); the catalog lists only in-scope + stretch.
SRS_TOTAL_FRS = 94
#: Non-FR tags allowed in ``fr`` markers (CLAUDE.md section 4).
TAGS: dict[str, str] = {
    "INFRA": "Infrastructure (bootstrap, DB schema)",
    "DEMO": "Demo target API with planted bugs",
    "M10": "Module 10 ML baseline",
}
#: FR group (or exact FR) -> implementing backend module(s).
MODULES: dict[str, str] = {
    "FR1": "app/auth", "FR2": "app/auth",
    "FR3": "services/project_service",
    "FR4": "services/parser, api/projects",
    "FR5": "services/odg",
    "FR6": "services/generator, services/session_service",
    "FR7": "services/executor",
    "FR10": "services/coverage",
    "FR17.1": "services/parser", "FR17.2": "services/odg", "FR17.5": "services/executor/dataset",
}
ATC_RE = re.compile(r"test_ATC_(\d+)")
PASSING = {"passed"}


@dataclass
class AtcGroup:
    """All pytest items of one ATC ID (one test function; parametrized rows are cases)."""

    atc: str
    scripts: set[str] = field(default_factory=set)
    fr: list[str] = field(default_factory=list)
    outcomes: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        """True if every case passed."""
        return bool(self.outcomes) and all(o in PASSING for o in self.outcomes)

    @property
    def result(self) -> str:
        """``PASS`` / ``FAIL``, with ``(k/n cases)`` for parametrized tests."""
        n = len(self.outcomes)
        k = sum(o in PASSING for o in self.outcomes)
        verdict = "PASS" if self.passed else "FAIL"
        return f"{verdict} ({k}/{n} cases)" if n > 1 else verdict

    @property
    def script(self) -> str:
        """The ``file::function`` of the test (sorted join if duplicated)."""
        return ", ".join(sorted(self.scripts))


def fr_sort_key(fr_id: str) -> tuple[int, ...]:
    """Natural order: FR2.1 < FR10.1 < FR17.5."""
    return tuple(int(n) for n in re.findall(r"\d+", fr_id))


def load_report(path: Path) -> dict[str, Any]:
    """Read the pytest-json-report file."""
    return json.loads(path.read_text(encoding="utf-8"))


def load_catalog(path: Path) -> dict[str, dict[str, Any]]:
    """Read the FR catalog as ``{fr_id: entry}``."""
    return {e["id"]: e for e in json.loads(path.read_text(encoding="utf-8"))}


def collect_items(report: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Normalise report tests to ``{atc, fr, script, outcome}``; also return item errors."""
    items, errors = [], []
    for test in report.get("tests", []):
        nodeid: str = test["nodeid"]
        script = nodeid.split("[", 1)[0]
        meta = test.get("metadata") or {}
        atc = meta.get("atc")
        if not meta:
            match = ATC_RE.search(script)
            atc = f"ATC-{int(match.group(1)):02d}" if match else None
            errors.append(f"{nodeid}: no RTM metadata (test did not reach its call phase)")
        if atc is None:
            errors.append(f"{nodeid}: test name has no ATC ID (test_ATC_XX_...)")
            atc = f"(none) {script}"
        items.append({"atc": atc, "fr": list(meta.get("fr", [])), "script": script,
                      "outcome": test.get("outcome", "error")})
    return items, errors


def group_by_atc(items: list[dict[str, Any]]) -> dict[str, AtcGroup]:
    """Group items by ATC ID, keeping marker order and every outcome."""
    groups: dict[str, AtcGroup] = {}
    for item in items:
        g = groups.setdefault(item["atc"], AtcGroup(item["atc"]))
        g.scripts.add(item["script"])
        g.outcomes.append(item["outcome"])
        for fr_id in item["fr"]:
            if fr_id not in g.fr:
                g.fr.append(fr_id)
    return dict(sorted(groups.items(), key=lambda kv: fr_sort_key(kv[0]) or (10**6,)))


def validate(groups: dict[str, AtcGroup], catalog: dict[str, dict[str, Any]]) -> list[str]:
    """Return the rule violations (duplicate ATC, missing marker, unknown ID)."""
    errors = []
    for g in groups.values():
        if len(g.scripts) > 1:
            errors.append(f"{g.atc}: duplicated ATC ID in {g.script}")
        if not g.fr:
            errors.append(f"{g.atc} ({g.script}): no fr marker")
        for fr_id in g.fr:
            if fr_id not in catalog and fr_id not in TAGS:
                errors.append(f"{g.atc} ({g.script}): fr marker '{fr_id}' is not in the SRS "
                              f"catalog or the tags list {sorted(TAGS)}")
    return errors


def module_for(fr_id: str) -> str:
    """Backend module implementing ``fr_id`` (exact ID first, then its FR group)."""
    return MODULES.get(fr_id) or MODULES.get(fr_id.split(".", 1)[0], "-")


def _short(text: str, limit: int = 90) -> str:
    text = " ".join(text.split()).replace("|", "/")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _git_commit() -> str:
    try:
        sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=REPO_ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], cwd=REPO_ROOT,
                               capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return f"{sha}-dirty" if dirty else sha


def render_markdown(
    report: dict[str, Any], catalog: dict[str, dict[str, Any]], groups: dict[str, AtcGroup],
    items: list[dict[str, Any]], commit: str,
) -> str:
    """Build the RTM document (sections a-e)."""
    in_scope = sorted((k for k, v in catalog.items() if v.get("status") == "in_scope"),
                      key=fr_sort_key)
    pairs = sorted(((fr_id, g) for g in groups.values() for fr_id in g.fr if fr_id in catalog),
                   key=lambda p: (fr_sort_key(p[0]), fr_sort_key(p[1].atc)))
    tested = {fr_id for fr_id, _ in pairs}
    passing = {fr_id for fr_id, g in pairs if g.passed}
    created = report.get("created")
    stamp = (datetime.fromtimestamp(created).astimezone().isoformat(timespec="seconds")
             if isinstance(created, int | float) else "unknown")

    out = [
        "# Requirement Traceability Matrix (RTM)", "",
        "Generated by `scripts/generate_rtm.py` from `reports/pytest_report.json` "
        "(`scripts/run_tests.ps1` / `.sh`) and `docs/design/fr_catalog.json`. Do not edit by "
        "hand. An ATC passes only if all of its cases pass.", "",
        "## (a) FR → feature → ATC → test script → result", "",
        "| FR ID | Requirement (short) | Feature / module | ATC ID | Test script | Result |",
        "|---|---|---|---|---|---|",
    ]
    for fr_id, g in pairs:
        entry = catalog[fr_id]
        scope = "" if entry.get("status") == "in_scope" else f" ({entry.get('status')})"
        out.append(f"| {fr_id}{scope} | {_short(entry['statement'])} | {entry['feature']} "
                   f"(`{module_for(fr_id)}`) | {g.atc} | `{g.script}` | {g.result} |")

    out += ["", "## (b) In-scope FRs with no test", ""]
    missing = [fr_id for fr_id in in_scope if fr_id not in tested]
    if missing:
        out += ["| FR ID | Requirement (short) | Status |", "|---|---|---|"]
        out += [f"| {f} | {_short(catalog[f]['statement'])} | NOT TESTED |" for f in missing]
    else:
        out.append("None: every in-scope FR has at least one ATC.")

    out += ["", "## (c) Non-FR tests", "", "| Tag | Meaning | ATC ID | Test script | Result |",
            "|---|---|---|---|---|"]
    for g in groups.values():
        for tag in (t for t in g.fr if t in TAGS):
            out.append(f"| {tag} | {TAGS[tag]} | {g.atc} | `{g.script}` | {g.result} |")

    n_pass = sum(g.passed for g in groups.values())
    items_pass = sum(i["outcome"] in PASSING for i in items)
    covered = len(passing & set(in_scope))
    out += [
        "", "## (d) Totals", "",
        "| Metric | Value |", "|---|---|",
        f"| pytest items (cases) | {len(items)} ({items_pass} passed, "
        f"{len(items) - items_pass} not passed) |",
        f"| ATC IDs (test functions) | {len(groups)} |",
        f"| ATC IDs passed | {n_pass} |",
        f"| ATC IDs failed | {len(groups) - n_pass} |",
        f"| In-scope FRs covered by a passing ATC | {covered}/{len(in_scope)} |",
        f"| Share of all SRS FRs ({SRS_TOTAL_FRS}) covered | "
        f"{covered}/{SRS_TOTAL_FRS} = {100 * covered / SRS_TOTAL_FRS:.1f}% |",
        "", "## (e) Run", "",
        f"- Test run: {stamp}",
        f"- Git commit: `{commit}`",
        f"- pytest exit code: {report.get('exitcode', 'unknown')}",
        "",
    ]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    """CLI entry point; returns the exit code (0 ok, 1 rule violations, 2 missing input)."""
    parser = argparse.ArgumentParser(description="Generate docs/RTM.md from the test report.")
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    parser.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    for path in (args.report, args.catalog):
        if not path.is_file():
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2

    report, catalog = load_report(args.report), load_catalog(args.catalog)
    items, errors = collect_items(report)
    groups = group_by_atc(items)
    errors += validate(groups, catalog)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_markdown(report, catalog, groups, items, _git_commit()),
                        encoding="utf-8", newline="\n")
    n_pass = sum(g.passed for g in groups.values())
    print(f"RTM written to {args.out}: {len(groups)} ATC IDs, {n_pass} passed, "
          f"{len(groups) - n_pass} failed, {len(items)} pytest items")
    in_scope = [k for k, v in catalog.items() if v.get("status") == "in_scope"]
    untested = [f for f in in_scope if not any(f in g.fr for g in groups.values())]
    if untested:
        print(f"warning: in-scope FRs with no test: {', '.join(untested)}", file=sys.stderr)
    for err in errors:
        print(f"error: {err}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
