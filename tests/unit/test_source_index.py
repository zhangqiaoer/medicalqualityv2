from app.core.document_index import SourceIndex
from app.schemas.document import Document


def test_projection_preserves_rows_and_original_sources():
    doc = Document(document_id="D", document_type="new_type", content={
        "医师签名": "示例", "医嘱": [{"药名/原~值": "药A", "给药时间": "09:00"}],
        "空": None,
    })
    index = SourceIndex([doc])
    projected, refs = index.project(document_types={"new_type"})
    assert "医师签名" not in projected[0]["content"]
    assert index.fields["D"]["/content/医师签名"] == "示例"
    assert projected[0]["content"]["医嘱"][0]["药名/原~值"] == {"id": "E001", "value": "药A"}
    assert refs["E001"] == ("D", "/content/医嘱/0/药名~1原~0值", "药A")
    assert refs["E002"][2] == "09:00"
    assert index.project(document_types=set()) == ([], {})
    assert doc.content["医师签名"] == "示例"
