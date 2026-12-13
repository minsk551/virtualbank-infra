"""Read only explicit T02 design inputs; write a non-secret document review receipt."""
import json
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = [
    "README_STAGE3.md", "docs/requirements.md", "docs/api.md", "docs/database.md",
    "docs/architecture.md", "docs/network.md", "docs/workflows.md",
    "docs/experiment-plan.md", "docs/cost-model.md", "docs/stage3-inputs.md",
    "docs/stage3-sources.md", "docs/traceability.md", "docs/stage3-handoff.md",
    "docs/decisions/ADR-002.md", "docs/environment.md", "docs/task-status.md", "ai-log.md",
]
checks = []


def check(name, passed, detail):
    checks.append({"name": name, "passed": bool(passed), "detail": detail})


texts = {}
for relative in DOCS:
    path = ROOT / relative
    check("document_exists:" + relative, path.is_file(), relative)
    if path.is_file():
        texts[relative] = path.read_text(encoding="utf-8-sig")

broken = []
for relative, body in texts.items():
    for match in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", body):
        target = match.group(1).split("#")[0]
        if not target or "://" in target or target.startswith(("sandbox:", "mailto:")):
            continue
        if not (ROOT / relative).parent.joinpath(target).resolve().exists():
            broken.append({"source": relative, "target": target})
check("relative_document_links", not broken, broken)

cap = json.loads((ROOT / "docs/capacity-plan.json").read_text(encoding="utf-8-sig"))
totals = []
for profile in cap["profiles"]:
    total = dict.fromkeys(["vm", "vcpu", "ram_gib", "primary_gib", "volumes"], 0)
    for role, count in profile["counts"].items():
        spec = cap["roles"][role]
        total["vm"] += count
        total["vcpu"] += spec["vcpu"] * count
        total["ram_gib"] += spec["ram_gib"] * count
        total["primary_gib"] += (spec["root_gib"] + spec["extra_gib"]) * count
        total["volumes"] += spec["volumes"] * count
    check("capacity:" + profile["id"], total == profile["expected"], total)
    fits = all(total[key] <= cap["quota"][key] for key in ["vm", "vcpu", "primary_gib", "volumes"])
    fits = fits and total["ram_gib"] <= cap["quota"]["ram_gib_assumed"]
    reserve = cap["quota"]["primary_gib"] - total["primary_gib"]
    check("quota_arithmetic_only:" + profile["id"], fits and reserve >= cap["assumptions"]["minimum_quota_storage_reserve_gib"], {"reserve_gib": reserve, "actual_availability_verified": False})
    totals.append({"profile": profile["id"], **total, "reserve_gib": reserve})

diagram_map = [
    ("docs/architecture.md", ["architecture.mmd"]),
    ("docs/database.md", ["database.mmd"]),
    ("docs/workflows.md", ["request.mmd", "deployment.mmd", "response.mmd"]),
]
diagram_count = 0
for relative, names in diagram_map:
    blocks = re.findall(r"```mermaid\s*\n(.*?)```", texts[relative], re.S)
    check("diagram_count:" + relative, len(blocks) == len(names), len(blocks))
    for name, block in zip(names, blocks):
        path = ROOT / "diagrams" / name
        identical = path.is_file() and path.read_text(encoding="utf-8").strip() == block.strip()
        check("diagram_source:" + name, identical, "source equality only; no renderer executed")
        diagram_count += 1

check("mermaid_fences_balanced", all(body.count("```") % 2 == 0 for body in texts.values()), "All code fences paired")
check("three_workflows", all((ROOT / "diagrams" / n).is_file() for n in ["request.mmd", "deployment.mmd", "response.mmd"]), "request/deployment/response")
for feature in ["F01", "F02", "F03", "F04", "F05", "F06"]:
    check("feature_trace:" + feature, feature in texts["docs/requirements.md"] and feature in texts["docs/traceability.md"], "design trace present; no functional test")
check("t00_t01_status", "| T00 | DONE" in texts["docs/task-status.md"] and "| T01 | DONE" in texts["docs/task-status.md"], "user report basis")
check("t02_scope", "DESIGN_ONLY" in texts["docs/stage3-handoff.md"] and "NOT_PERFORMED" in texts["docs/stage3-handoff.md"], "design completion only")
check("unmeasured_capacity", cap["quota"]["current_used"] is None and cap["quota"]["current_available"] is None, "no invented usage")

result = {
    "reviewed_at": datetime.now(timezone(timedelta(hours=9))).isoformat(),
    "scope": "T02_DOCUMENTS_AND_CAPACITY_ONLY",
    "result": "PASS" if all(c["passed"] for c in checks) else "FAIL",
    "checks": checks,
    "planned_capacity": totals,
    "diagram_count": diagram_count,
    "service_tests_run": False,
    "cloud_calls_run": False,
    "mermaid_rendered": False,
    "limitations": ["Current quota usage, offerings, network controls, entry path and HA are not verified", "Diagram source equality and fence checks do not establish rendering or service correctness"],
}
destination = ROOT / "evidence/T02/design-review.json"
destination.parent.mkdir(parents=True, exist_ok=True)
destination.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"result": result["result"], "checks": len(checks), "failed": [c for c in checks if not c["passed"]], "diagram_count": diagram_count}, ensure_ascii=False))
raise SystemExit(0 if result["result"] == "PASS" else 1)
