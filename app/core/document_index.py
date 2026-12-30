from app.schemas.document import Document


def index_fields(value, path="/content"):
    if isinstance(value, dict):
        for key, child in value.items():
            token = key.replace("~", "~0").replace("/", "~1")
            yield from index_fields(child, f"{path}/{token}")
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from index_fields(child, f"{path}/{index}")
    else:
        yield path, value


class EvidenceIndex:
    def __init__(self, documents: list[Document]):
        self.fields = {doc.document_id: dict(index_fields(doc.content)) for doc in documents}


class SourceIndex(EvidenceIndex):
    """Request-local index of original document leaves and compact model references."""

    DEFAULT_METADATA = frozenset({
        "医师签名", "医生签名", "护士签名", "签名", "科室", "床号", "病案号",
        "住院号", "患者ID", "患者姓名", "身份证号", "联系电话",
    })

    def __init__(self, documents: list[Document]):
        super().__init__(documents)
        self.documents = {doc.document_id: doc for doc in documents}

    def project(self, *, document_types=None, excluded_keys=DEFAULT_METADATA):
        """Return compact model documents and the server-side ID-to-source map.

        Select document types only when the rule supplies a validated scope.
        Keep clinical timestamps and preserve row nesting for arrays of objects.
        """
        from .evidence_projection import project_documents

        return project_documents(self.documents.values(), document_types, excluded_keys)
