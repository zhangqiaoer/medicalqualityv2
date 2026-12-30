from datetime import datetime, timedelta, timezone

from pydantic import model_validator

from .base import Model, Text
from .document import Document

LOCAL_TZ = timezone(timedelta(hours=8))


def _sort_time(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.max.replace(tzinfo=timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=LOCAL_TZ)
    return dt


class Rule(Model):
    rule_id: Text
    description: Text


class Request(Model):
    rule: Rule
    documents: list[Document]

    @model_validator(mode="after")
    def unique_documents(self):
        if len({doc.document_id for doc in self.documents}) != len(self.documents):
            raise ValueError("document_id 必须唯一")
        return self

    def ordered(self):
        return sorted(
            self.documents,
            key=lambda doc: (doc.document_time is None, _sort_time(doc.document_time)),
        )
