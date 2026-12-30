"""Registry of document-type-specific normalizers."""

from . import inpatient_record_homepage

NORMALIZERS = {
    "inpatient_record_homepage": inpatient_record_homepage.normalize,
    "住院病案首页": inpatient_record_homepage.normalize,
}


def normalize_document(doc):
    normalizer = NORMALIZERS.get(doc.document_type)
    if normalizer is None:
        return doc
    return doc.model_copy(update={"content": normalizer(doc.content)})
