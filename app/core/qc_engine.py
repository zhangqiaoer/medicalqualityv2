from functools import lru_cache

from app.config import medicine_directory, positive
from app.knowledge.medication.retrieval import Medicine
from app.llm.client import Client, ModelFailure
from app.prompts import ASSESS_PROMPTS, EXTRACT_PROMPTS
from app.schemas.result import (Assessments, Issue, MedicationAssessments,
                                MedicationResult, Report, Result, Targets)

from .context_manager import batches
from .document_index import SourceIndex
from .evidence_validator import resolve_short_reference

class Engine:
    def __init__(self, client, medicine=None):
        self.client = client
        self.medicine = medicine
        self.batch_size = positive("LLM_BATCH_SIZE", 4)

    def call(self, prompt, payload, schema, trace):
        try:
            return self.client.complete(prompt, payload, schema, trace)
        except ModelFailure as exc:
            if not exc.retryable:
                raise
            return self.client.complete(prompt, payload, schema, trace)

    def run(self, kind, request, trace=None):
        report = Report(results=[])
        documents = request.ordered()
        if not documents:
            return report
        projected, references = SourceIndex(documents).project()
        shared = {"rule": request.rule.model_dump(), "documents": projected}
        target_sources = {}

        def verify(refs, target_id, phase):
            verified = []
            for ref in refs:
                resolved, issue = resolve_short_reference(references, ref)
                if issue:
                    report.issues.append(Issue(code=f"{phase}_{issue}", target_id=target_id,
                                               evidence_id=ref.evidence_id))
                if resolved is not None and resolved not in verified:
                    verified.append(resolved)
            return verified

        try:
            extracted = self.call(EXTRACT_PROMPTS[kind], shared, Targets, trace)
        except ModelFailure as exc:
            report.issues.append(Issue(code=f"extraction_{exc.code}"))
            return report

        targets = {}
        catalogs = {}
        for number, target in enumerate(extracted.targets, 1):
            target_id = f"T{number:03d}"
            sources = []
            accepted = []
            for ref in target.sources:
                verified = verify([ref], target_id, "target")
                if verified:
                    sources.extend(verified)
                    if target.name in ref.quote and ref not in accepted:
                        accepted.append(ref)
            valid_sources = [ref for ref in sources if target.name in ref.quote]
            for ref in sources:
                if ref not in valid_sources:
                    report.issues.append(Issue(code="target_quote_name_mismatch", target_id=target_id,
                                               reference=ref))
            if not valid_sources:
                report.issues.append(Issue(code="target_name_unverified", target_id=target_id))
                continue
            target_sources[target_id] = list({(r.document_id, r.path, r.quote): r for r in valid_sources}.values())
            targets[target_id] = target.model_copy(update={"sources": accepted})
            if kind == "medication" and self.medicine is not None:
                catalogs[target_id] = self.medicine.retrieve(target.name)

        def evaluate(ids, candidate_limit):
            payload = {**shared, "targets": []}
            allowed = {}
            if kind == "medication":
                payload["guidelines"] = {}
            for target_id in ids:
                item = {"target_id": target_id, **targets[target_id].model_dump()}
                if kind == "medication":
                    allowed[target_id] = {
                        entry.guideline_id: entry for entry in catalogs.get(target_id, [])[:candidate_limit]
                    }
                    item["guideline_ids"] = list(allowed[target_id])
                    payload["guidelines"].update(
                        {key: item.entry for key, item in allowed[target_id].items()}
                    )
                payload["targets"].append(item)
            schema = MedicationAssessments if kind == "medication" else Assessments
            try:
                assessments = self.call(ASSESS_PROMPTS[kind], payload, schema, trace).results
                received = [item.target_id for item in assessments]
                if len(received) != len(ids) or set(received) != set(ids):
                    assessments = self.call(ASSESS_PROMPTS[kind], payload, schema, trace).results
                    received = [item.target_id for item in assessments]
                    if len(received) != len(ids) or set(received) != set(ids):
                        raise ModelFailure("invalid_target_ids")
            except ModelFailure as exc:
                if len(ids) > 1:
                    half = len(ids) // 2
                    evaluate(ids[:half], candidate_limit)
                    evaluate(ids[half:], candidate_limit)
                    return
                if exc.code == "context_limit" and any(allowed.values()):
                    report.issues.append(Issue(code="guideline_budget_reduced", target_id=ids[0]))
                    evaluate(ids, len(allowed[ids[0]]) // 2)
                    return
                target_id = ids[0]
                report.issues.append(Issue(code=f"assessment_{exc.code}", target_id=target_id))
                add_result(target_id, {
                    "qc_status": "unable_to_assess", "reason": f"评价未完成（{exc.code}）。",
                    "evidence": [], "missing_information": [],
                    "suggestion": "请核实评价失败原因后重试，必要时人工复核当前对象。",
                }, [])
                return

            by_id = {item.target_id: item for item in assessments}
            for target_id in ids:
                item = by_id[target_id]
                citations = []
                if kind == "medication":
                    for guideline_id in dict.fromkeys(item.guideline_ids):
                        citation = allowed[target_id].get(guideline_id)
                        if citation is None:
                            report.issues.append(Issue(code="guideline_not_authorized",
                                                       target_id=target_id, guideline_id=guideline_id))
                        else:
                            citations.append(citation)
                values = item.model_dump(exclude={"target_id", "guideline_ids", "evidence"})
                values["evidence"] = verify(item.evidence, target_id, "evidence")
                add_result(target_id, values, citations)

        def add_result(target_id, values, citations):
            target = targets[target_id]
            fields = {"target": target.name, "target_sources": target_sources[target_id], **values}
            if kind == "medication":
                report.results.append(MedicationResult(
                    **fields, guideline_ids=[entry.guideline_id for entry in citations], guidelines=citations,
                    retrieved_guidelines=catalogs.get(target_id, [])))
            else:
                report.results.append(Result(**fields))

        ids = list(targets)
        for batch in batches(ids, self.batch_size):
            evaluate(batch, None)
        return report


@lru_cache
def get_engine():
    return Engine(Client())


@lru_cache
def get_medication_engine():
    return Engine(Client(), Medicine(medicine_directory()))
