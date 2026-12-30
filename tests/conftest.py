import pytest


@pytest.fixture
def request_data():
    return {
        "rule": {"rule_id": "R", "description": "仅评价本次虚构目标"},
        "documents": [
            {"document_id": "B", "document_type": "new/chart", "document_time": "2026-12-01T12:00:00+08:00",
             "content": {"结论": "反证乙", "未记录": None}},
            {"document_id": "A", "document_type": "arbitrary", "document_time": "2026-12-01T01:00:00Z",
             "content": {"a/~": ["模拟对象", "另一个手术"], "结论": "反证甲", "flag": False, "数值": 42}},
        ],
    }
