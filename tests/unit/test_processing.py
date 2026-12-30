import json

import pytest
from pydantic import ValidationError

from app.core.document_index import EvidenceIndex
from app.core.evidence_validator import matches, verify
from app.core.qc_engine import Engine
from app.llm.client import Client, ModelFailure
from app.schemas.evidence import Reference
from app.schemas.request import Request
from scripts.evaluate_cases import load_case
from tests.support import Mock, ref


def test_index_and_times(request_data):
    request = Request.model_validate(request_data)
    assert [doc.document_id for doc in request.ordered()] == ["A", "B"]
    index = EvidenceIndex(request.documents)
    assert index.fields["A"]["/content/a~1~0/0"] == "模拟对象"
    assert matches(index.fields["A"]["/content/flag"], "false")
    assert matches(index.fields["A"]["/content/数值"], "42")
    assert matches(index.fields["B"]["/content/未记录"], "null")
    request_data["documents"].append(request_data["documents"][0])
    with pytest.raises(ValidationError, match="document_id"):
        Request.model_validate(request_data)


def test_context(request_data, monkeypatch):
    monkeypatch.setenv("LLM_CONTEXT_TOKENS", "1")
    monkeypatch.setenv("LLM_OUTPUT_TOKENS", "1")
    trace = []
    report = Engine(Client()).run("diagnosis", Request.model_validate(request_data), trace)
    assert report.issues[0].code == "extraction_context_limit"
    assert trace[0]["error"] == "context_limit"
    assert not report.results


def test_retry_and_failed_assessment(request_data):
    class Broken(Mock):
        attempts = 0

        def complete(self, prompt, payload, schema, trace):
            if "targets" in payload:
                self.attempts += 1
                raise ModelFailure("model_invalid_output", retryable=True)
            return super().complete(prompt, payload, schema, trace)

    mock = Broken()
    report = Engine(mock).run("surgery", Request.model_validate(request_data))
    assert mock.attempts == 6
    assert [item.qc_status for item in report.results] == ["unable_to_assess"] * 2
    assert all(not item.evidence for item in report.results)


def test_loader(request_data, tmp_path):
    directory = tmp_path / "cases" / "CASE_0001"
    directory.mkdir(parents=True)
    for doc in request_data["documents"]:
        (directory / f"DOC_{doc['document_id']}.json").write_text(json.dumps(doc))
    assert [doc.document_id for doc in load_case(tmp_path, "CASE_0001")] == ["A", "B"]
    assert [doc.document_id for doc in load_case(tmp_path, "CASE_0001", types=["new/chart"])] == ["B"]


def test_ambiguous_path_is_not_guessed(request_data):
    request_data["documents"][0]["content"]["另一字段"] = "反证乙"
    index = EvidenceIndex(Request.model_validate(request_data).documents)
    candidate = Reference(**ref("B", "/wrong", "反证乙"))
    assert verify(index, candidate) == (None, "ambiguous_quote")


def test_distinct_events_with_same_name(request_data):
    class Events(Mock):
        def complete(self, prompt, payload, schema, trace):
            if "targets" not in payload:
                assert payload["rule"]["description"] == "仅评价本次虚构目标"
                return schema.model_validate({"targets": [
                    {"name": "模拟对象", "event_context": phase,
                     "sources": [{"evidence_id": node["id"], "quote": "模拟对象"}]}
                    for phase, node in [("拟行", payload["documents"][0]["content"]["a/~"][0]),
                                             ("执行", payload["documents"][1]["content"]["事件"])]
                ]})
            assert [item["event_context"] for item in payload["targets"]] == ["拟行", "执行"]
            return super().complete(prompt, payload, schema, trace)

    request_data["documents"][0]["content"]["事件"] = "已执行模拟对象"
    report = Engine(Events()).run("surgery", Request.model_validate(request_data))
    assert [item.target for item in report.results] == ["模拟对象", "模拟对象"]
    assert [item.target_sources[0].document_id for item in report.results] == ["A", "B"]
