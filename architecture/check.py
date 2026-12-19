"""Validate the architecture overlay against the unchanged baseline. Python 3.9+."""
import csv
import io
import re
import sys
from collections import Counter
from graphlib import TopologicalSorter
from pathlib import Path

root = Path(__file__).resolve().parent


def load(name, key):
    with (root.parent / (name + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    index = {row[key]: row for row in rows}
    assert len(rows) == len(index), name
    return index


def module(row):
    domain = row["owner"]
    n = int(row["requirement_id"].split("-")[-1])
    if domain == "QUANT":
        if 18 <= n <= 56:
            return "FACTOR"
        if n >= 75:
            return "BACKTEST"
    if domain == "PORT":
        if n in {40, 47, 48, 55, 56, 57, 67, 68, 69, 70, 71, 82, 85, 86}:
            return "LEDGER"
        if n >= 97:
            return "TRADE"
    return {"EXT": "OPS", "TOOLS": "UI", "IO": "DATA", "TRACK": "ALERT",
            "PLATFORM": "OPS", "BACKUP": "OPS"}.get(domain, domain)


def table(name):
    lines = (root / (name + ".md")).read_text(encoding="utf-8").splitlines()
    return [line.split("|") for line in lines if re.match(r"^[A-Z]+[|]", line)]


assert __debug__, "Do not disable assertions"
if not __debug__:
    raise SystemExit(1)
sources = load("SOURCE_REQUIREMENTS", "source_id")
links = load("TRACEABILITY", "source_id")
req = load("REQUIREMENTS", "requirement_id")
tasks = load("TASK_BACKLOG", "task_id")
tests = load("TEST_ACCEPTANCE", "test_id")
owners = load("CAPABILITY_OWNERSHIP", "requirement_id")
assert sources.keys() == links.keys() and len(sources) == 2642
assert req.keys() == owners.keys() and len(req) == 2606
graph = {r[0]: r[2].split() if r[2] != "无" else [] for r in table("MODULE_ARCHITECTURE")}
assert len(graph) == len(table("MODULE_ARCHITECTURE")) == 27
assert graph.keys() == {r[0] for r in table("INTERFACE_CONTRACTS")}
assert set(TopologicalSorter(graph).static_order()) == graph.keys()
dep = (root / "diagrams/dependencies.md").read_text(encoding="utf-8")
assert set(re.findall(r"([A-Z]+) --> ([A-Z]+)", dep)) == {
    (a, b) for a in graph for b in graph[a]}
out = io.StringIO()
writer = csv.writer(out, lineterminator="\n")
writer.writerow("REQ SRC source_types confirmation owner ARCH CONTRACT TASK TEST ACCEPTANCE result RELEASE".split())
seen = []
for key, r in req.items():
    assert owners[key]["owner"] == r["owner"]
    ids = r["source_ids"].split("|")
    for sid in ids:
        assert sources[sid]["requirement_id"] == links[sid]["requirement_id"] == key
    seen.extend(ids)
    assert set(r["source_types"].split("|")) == {sources[s]["source_type"] for s in ids}
    task, test, ac = (r[x + "_id"] for x in ("task", "test", "acceptance"))
    assert tasks[task]["requirement_id"] == tests[test]["requirement_id"] == key
    assert tests[test]["acceptance_id"] == ac
    arch = module(r)
    writer.writerow([key, r["source_ids"], r["source_types"], r["confirmation_status"],
                     r["owner"], "ARCH-" + arch, "CONTRACT-" + arch, task, test, ac,
                     r["acceptance_status"], "UNASSIGNED"])
assert len(seen) == len(set(seen)) == len(sources)
assert set(map(module, req.values())) == graph.keys()
overlay = root / "TRACEABILITY.csv"
if sys.argv[1:] == ["--generate"]:
    overlay.write_text(out.getvalue(), encoding="utf-8")
docs = list(root.rglob("*.md"))
assert len(list((root / "adr").glob("*.md"))) == 16
assert len(list((root / "diagrams").glob("*.md"))) == 5
index = (root / "README.md").read_text(encoding="utf-8")
for path in docs:
    body = path.read_text(encoding="utf-8")
    if path.parent == root and path.name != "README.md":
        assert path.name in index, path
    if path.parent.name == "adr":
        assert path.name in (root / "ARCHITECTURE_DECISIONS.md").read_text(encoding="utf-8")
    if path.parent.name == "diagrams":
        assert "```mermaid" in body and body.count("```") == 2
    for link in re.findall(r"\]\(([^)]+)\)", body):
        if not link.startswith("https://"):
            assert (path.parent / link).is_file(), link
    for rid in re.findall(r"REQ-[A-Z]+-\d{4}", body):
        assert rid in req, rid
assert overlay.read_text(encoding="utf-8") == out.getvalue()
print(len(docs), "docs", len(graph), "modules", len(seen), "sources", len(req), "requirements")
print(Counter(r["confirmation_status"] for r in req.values()))
