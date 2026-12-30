import argparse
import json
import os
import re
from collections import Counter
from pathlib import Path
from statistics import mean, quantiles
from tempfile import mkdtemp
from time import perf_counter

from app.config import ROOT
from app.schemas.document import Document
from app.schemas.request import Request
from app.services import diagnosis_service, medication_service, surgery_service
from pydantic import ValidationError


def load_case(root, case, ids=(), types=()):
    if not re.fullmatch(r"CASE_\d{4}", case):
        raise ValueError("病例编号须符合 CASE_XXXX")
    paths = sorted((root / "cases" / case).glob("DOC_*.json"))
    if not paths:
        raise ValueError(f"{case} 无文书文件")
    documents = [Document.model_validate_json(path.read_text(encoding="utf-8")) for path in paths]
    selected = [doc for doc in documents if (not ids or doc.document_id in ids)
                and (not types or doc.document_type in types)]
    if not selected or set(ids) - {doc.document_id for doc in selected}:
        raise ValueError(f"{case} 文书选择为空或指定文书未找到")
    return sorted(selected, key=lambda doc: doc.document_time)


def measure(rows):
    reports = [row["result"] for row in rows if row.get("result") is not None]
    results = [result for report in reports for result in report["results"]]
    issues = [issue for report in reports for issue in report["issues"]]
    evidence = [ref for result in results for ref in result["target_sources"] + result["evidence"]]
    refs = [issue for issue in issues if issue.get("reference")]
    failed = [issue for issue in refs if not issue["code"].endswith("_path_repaired")]
    repaired = len(refs) - len(failed)
    attempted_refs = len(evidence) + len(failed)
    used = sum(len(item.get("guideline_ids", [])) for item in results)
    rejected = sum(issue["code"] == "guideline_not_authorized" for issue in issues)
    calls = [call for row in rows for call in row["model_calls"]]
    durations = [row["seconds"] for row in rows]

    def rate(n, d):
        return n / d if d else None

    return {
        "request_count": len(rows),
        "service_success_rate": rate(len(reports), len(rows)),
        "model_processing_complete_rate": rate(sum(
            not any(item["code"].startswith(("extraction_", "assessment_"))
                    for item in report["issues"]) for report in reports), len(rows)),
        "target_count": len(results),
        "status_counts": dict(Counter(result["qc_status"] for result in results)),
        "document_id_pass_rate": rate(attempted_refs - sum(
            issue["code"].endswith("_unknown_document") for issue in refs), attempted_refs),
        "original_path_pass_rate": rate(len(evidence) - repaired, attempted_refs),
        "verified_quote_rate": rate(len(evidence), attempted_refs),
        "cross_document_target_rate": rate(sum(
            len({ref["document_id"] for ref in item["target_sources"] + item["evidence"]}) > 1
            for item in results), len(results)),
        "guideline_ownership_pass_rate": rate(used, used + rejected),
        "context_limit_rate": rate(sum(call.get("error") == "context_limit" for call in calls), len(calls)),
        "mean_seconds": mean(durations) if durations else None,
        "p95_seconds": quantiles(durations, n=100, method="inclusive")[94]
        if len(durations) > 1 else next(iter(durations), None),
        "reported_tokens": {key: sum((call.get("usage") or {}).get(key) or 0 for call in calls)
                            for key in ("prompt_tokens", "completion_tokens", "total_tokens")},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--case", action="append", required=True)
    parser.add_argument("--kind", required=True, choices=["diagnosis", "surgery", "medication"])
    parser.add_argument("--rule-id", required=True)
    parser.add_argument("--rule", required=True)
    parser.add_argument("--document-id", action="append", default=[])
    parser.add_argument("--document-type", action="append", default=[])
    parser.add_argument("--data-root", type=Path, default=ROOT / "TestData")
    args = parser.parse_args()
    os.umask(0o077)
    output = ROOT / "outputs"
    output.mkdir(exist_ok=True)
    run = Path(mkdtemp(prefix=f"{args.kind}-", dir=output))
    services = {"diagnosis": diagnosis_service, "medication": medication_service,
                "surgery": surgery_service}
    rows = []
    for number, case in enumerate(args.case, 1):
        start = perf_counter()
        row = {"case": case, "model_calls": [], "result": None}
        try:
            documents = load_case(args.data_root, case, args.document_id, args.document_type)
            request = Request(rule={"rule_id": args.rule_id, "description": args.rule}, documents=documents)
            row["result"] = services[args.kind].evaluate(request, row["model_calls"]).model_dump(mode="json")
        except (ValidationError, ValueError, OSError) as exc:
            row["error"] = type(exc).__name__
        row["seconds"] = perf_counter() - start
        safe_case = case if re.fullmatch(r"CASE_\d{4}", case) else "invalid"
        (run / f"{number:03d}_{safe_case}.json").write_text(
            json.dumps(row, ensure_ascii=False, indent=2), encoding="utf-8")
        rows.append(row)
    summary = measure(rows)
    (run / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(run)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
