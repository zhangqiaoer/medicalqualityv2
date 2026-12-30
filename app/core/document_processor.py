from .normalizers import normalize_document


def prepare_documents(request):
    """Sort documents stably, apply document-type normalizers, and build the shared model payload."""
    documents = [normalize_document(doc) for doc in request.ordered()]
    payload = {
        "rule": request.rule.model_dump(),
        "documents": [doc.model_dump(mode="json") for doc in documents],
    }
    return documents, payload
