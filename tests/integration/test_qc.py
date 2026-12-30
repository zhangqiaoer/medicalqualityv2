import json
from importlib import import_module

import anyio
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.mcp.server import server
from app.core.qc_engine import Engine
from app.knowledge.medication.retrieval import Medicine
from app.schemas.request import Request
from tests.support import Mock


@pytest.mark.parametrize("kind", ["diagnosis", "surgery", "medication"])
def test_http_and_mcp(kind, monkeypatch, request_data):
    engine = Engine(Mock())
    service = import_module(f"app.services.{kind}_service")
    monkeypatch.setattr(service, "evaluate", lambda request: engine.run(kind, request))
    http = TestClient(app)
    assert http.get("/health").status_code == 200
    response = http.post("/qc/" + kind, json=request_data)
    assert response.status_code == 200
    report = response.json()

    async def call():
        tools = await server.list_tools()
        assert {tool.name for tool in tools} == {"diagnosis_qc", "surgery_qc", "medication_qc"}
        return await server.call_tool(kind + "_qc", request_data)

    _, structured = anyio.run(call)
    assert structured == report
    first, second = report["results"]
    assert first["qc_status"] == "contradicted"
    assert second["qc_status"] == "insufficient_evidence"
    assert [item["document_id"] for item in first["evidence"]] == ["A", "B"]
    assert first["evidence"][0]["path"] == "/content/结论"
    assert first["evidence"][0]["reason"] == "这条记录与当前对象冲突。"
    assert first["evidence"][1]["reason"] is None
    assert set(first["target_sources"][0]) == {"document_id", "path", "quote"}
    assert {issue["code"] for issue in report["issues"]} == {
        "evidence_unknown_evidence_id", "evidence_quote_not_found"}
    assert http.post("/qc/" + kind, json={**request_data, "documents": []}).json()["results"] == []


def test_medicine(request_data, tmp_path):
    (tmp_path / "synthetic_2020_QC.json").write_text(
        json.dumps({"模拟对象": {"synthetic": "内容"}, "模拟对象乙": {"synthetic": "近名"}}))
    store = Medicine(tmp_path)
    citation, = store.retrieve("模拟对象", 6)
    assert store.retrieve("模拟对象甲", 6)
    assert not store.retrieve("完全不同的药物", 6)
    report = Engine(Mock([citation.guideline_id, "bad"]), store).run(
        "medication", Request.model_validate(request_data))
    assert report.results[0].guidelines == [citation]
    assert report.results[0].retrieved_guidelines == [citation]
    assert not report.results[1].guideline_ids
    assert any(issue.code == "guideline_not_authorized" for issue in report.issues)
