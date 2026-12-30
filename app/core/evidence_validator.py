import json

from app.schemas.evidence import Evidence, ModelEvidence, Reference


def matches(value, quote):
    if isinstance(value, str):
        return quote in value
    return quote == json.dumps(value, allow_nan=False)


def verify(index, ref: Reference):
    fields = index.fields.get(ref.document_id)
    if fields is None:
        return None, "unknown_document"
    if ref.path in fields and matches(fields[ref.path], ref.quote):
        return ref, None
    candidates = [path for path, value in fields.items() if matches(value, ref.quote)]
    if len(candidates) == 1:
        return ref.model_copy(update={"path": candidates[0]}), "path_repaired"
    return None, "ambiguous_quote" if candidates else "quote_not_found"


def resolve_short_reference(references, ref):
    source = references.get(ref.evidence_id)
    if source is None:
        return None, "unknown_evidence_id"
    document_id, path, value = source
    if not matches(value, ref.quote):
        return None, "quote_not_found"
    fields = {"document_id": document_id, "path": path, "quote": ref.quote}
    if isinstance(ref, ModelEvidence):
        return Evidence(**fields, relation=ref.relation, reason=ref.reason), None
    return Reference(**fields), None
