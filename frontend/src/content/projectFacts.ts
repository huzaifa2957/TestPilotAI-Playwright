// "Project in numbers" on the landing page (M00). Every value is copied from a file in this
// repository; nothing is estimated. Update these when the source files change.

export interface ProjectFact {
  value: string;
  label: string;
  detail: string;
  source: string; // repo file the value is taken from
}

export const PROJECT_FACTS: ProjectFact[] = [
  {
    // docs/RTM.md, section (d) Totals: "Share of all SRS FRs (94) covered | 31/94 = 33.0%";
    // also docs/IMPLEMENTATION_SUMMARY.md section a.
    value: "31 / 94",
    label: "SRS functional requirements",
    detail: "implemented and covered by a passing ATC (33.0%)",
    source: "docs/RTM.md",
  },
  {
    // docs/RTM.md, section (d) Totals: "pytest items (cases) | 172 (172 passed, 0 not passed)"
    // and "ATC IDs passed | 41".
    value: "172",
    label: "automated test cases passing",
    detail: "across 41 / 41 ATC IDs, 0 failing",
    source: "docs/RTM.md",
  },
  {
    // docs/IMPLEMENTATION_SUMMARY.md section e: "Detection rate of the functional tests:
    // 5/5 detectable bugs (5/6 overall)". BUG-06 is an authorization fault (security testing).
    value: "5 / 5",
    label: "planted functional bugs detected",
    detail: "in the demo bookstore API by generated tests",
    source: "docs/IMPLEMENTATION_SUMMARY.md",
  },
  {
    // ml/reports/metrics.json (Prompt 24 retrain): "f1_macro": 0.4246 and
    // "baseline_majority.f1_macro": 0.2246 (63-row test set, 314 unique rows from 15 projects;
    // see IMPLEMENTATION_SUMMARY section d for its limitations).
    value: "0.42",
    label: "ML macro F1 (outcome prediction)",
    detail: "Random Forest baseline vs 0.22 for the majority class",
    source: "ml/reports/metrics.json",
  },
];
