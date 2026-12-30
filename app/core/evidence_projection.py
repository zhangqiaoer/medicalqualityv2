def project_documents(documents, document_types, excluded_keys):
    projected = []
    references = {}

    def visit(value, document_id, path):
        if isinstance(value, dict):
            return {
                key: visit(child, document_id, path + "/" + key.replace("~", "~0").replace("/", "~1"))
                for key, child in value.items() if key not in excluded_keys
            }
        if isinstance(value, list):
            return [visit(child, document_id, f"{path}/{i}") for i, child in enumerate(value)]
        if value is None or isinstance(value, str) and not value.strip():
            return value
        evidence_id = f"E{len(references) + 1:03d}"
        references[evidence_id] = (document_id, path, value)
        return {"id": evidence_id, "value": value}

    for doc in documents:
        if document_types is not None and doc.document_type not in document_types:
            continue
        projected.append({
            **doc.model_dump(mode="json", exclude={"content"}),
            "content": visit(doc.content, doc.document_id, "/content"),
        })
    return projected, references
