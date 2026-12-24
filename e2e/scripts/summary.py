"""Print the failed tests of the last run (results/results.json)."""
import json
import re

data = json.load(open("results/results.json", encoding="utf-8"))
def walk(suite):
    for spec in suite.get("specs", []):
        for t in spec["tests"]:
            yield spec["title"], t
    for child in suite.get("suites", []):
        yield from walk(child)
for s in data["suites"]:
    for title, t in walk(s):
        if t["status"] in ("unexpected", "flaky"):
            err = t["results"][-1].get("error", {}).get("message", "")
            print(f"[{t['projectName']}] {title} ({t['status']})\n   ", re.sub(r"\x1b\[\d+m", "", err)[:600])
print(data["stats"])
