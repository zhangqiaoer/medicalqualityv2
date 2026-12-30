from .base import Model, Relation, Text


class Reference(Model):
    document_id: Text
    path: str
    quote: Text


class Evidence(Reference):
    relation: Relation
    reason: Text | None = None


class ModelReference(Model):
    evidence_id: Text
    quote: Text


class ModelEvidence(ModelReference):
    relation: Relation
    reason: Text | None
