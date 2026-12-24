#!/usr/bin/env bash
# Run the backend test suite and write the reports to reports/ (Prompt 16).
#   reports/pytest_report.json   (pytest-json-report; input of scripts/generate_rtm.py)
#   reports/test_report.html     (pytest-html, self-contained)
#   reports/coverage_html/       (pytest-cov HTML, plus term-missing on stdout)
# Extra arguments are passed to pytest. Exit code = pytest's exit code.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/reports"
cd "$ROOT/backend" || exit 2
pytest --json-report --json-report-file=../reports/pytest_report.json \
       --html=../reports/test_report.html --self-contained-html \
       --cov=app --cov-report=html:../reports/coverage_html \
       --cov-report=term-missing "$@"
exit $?
