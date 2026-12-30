def ref(doc, path, quote):
    return {"document_id": doc, "path": path, "quote": quote}


class Mock:
    def __init__(self, guidelines=None):
        self.guidelines = guidelines or []

    def complete(self, prompt, payload, schema, trace):
        assert [doc["document_id"] for doc in payload["documents"]] == ["A", "B"]
        if "targets" not in payload:
            return schema.model_validate({"targets": [
                {"name": name, "event_context": "本次", "sources": [{"evidence_id": payload["documents"][0]["content"]["a/~"][i]["id"], "quote": name}]}
                for i, name in enumerate(["模拟对象", "另一个手术"])]})
        data = []
        for item in payload["targets"]:
            refs = [{**{"evidence_id": payload["documents"][0]["content"]["结论"]["id"], "quote": "反证甲"}, "relation": "contradicts", "reason": "这条记录与当前对象冲突。"},
                    {**{"evidence_id": payload["documents"][1]["content"]["结论"]["id"], "quote": "反证乙"}, "relation": "contradicts", "reason": None},
                    {**{"evidence_id": payload["documents"][1]["content"]["结论"]["id"], "quote": "虚假引文"}, "relation": "supports", "reason": None}, {"evidence_id": "E99999", "quote": "不存在", "relation": "context", "reason": None}]
            result = {"target_id": item["target_id"],
                      "qc_status": "contradicted" if item["target_id"] == "T001" else "insufficient_evidence",
                      "evidence": refs if item["target_id"] == "T001" else [],
                      "reason": "虚构测试理由", "missing_information": [], "suggestion": "请复核相关证据。"}
            if "guidelines" in payload:
                result["guideline_ids"] = self.guidelines
            data.append(result)
        return schema.model_validate({"results": data})
