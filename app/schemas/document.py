from datetime import datetime

from pydantic import JsonValue

from .base import Model, Text


class Document(Model):
    document_id: Text
    document_type: Text
    document_time: datetime | None = None
    content: JsonValue
