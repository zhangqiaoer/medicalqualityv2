from pydantic import Field, JsonValue, model_validator

from .base import Model, Status, Text
from .evidence import Evidence, ModelEvidence, ModelReference, Reference


class Target(Model):
    name: Text
    event_context: Text
    sources: list[ModelReference]


class Targets(Model):
    targets: list[Target]


class Assessment(Model):
    target_id: Text
    qc_status: Status
    reason: Text
    evidence: list[ModelEvidence]
    missing_information: list[Text]
    suggestion: Text | None

    @model_validator(mode="after")
    def validate_suggestion(self):
        if (self.qc_status == "supported") != (self.suggestion is None):
            raise ValueError("supported requires null suggestion; other states require text")
        return self


class MedicationAssessment(Assessment):
    guideline_ids: list[Text]


class Assessments(Model):
    results: list[Assessment]


class MedicationAssessments(Model):
    results: list[MedicationAssessment]


class Citation(Model):
    guideline_id: Text
    name: Text
    source: Text
    version: str | None
    entry: dict[str, JsonValue]


class Issue(Model):
    code: str
    target_id: str | None = None
    reference: Reference | None = None
    guideline_id: str | None = None
    evidence_id: str | None = None


class Result(Model):
    target: Text
    qc_status: Status
    reason: Text
    target_sources: list[Reference]
    evidence: list[Evidence]
    missing_information: list[Text]
    suggestion: Text | None = None


class MedicationResult(Result):
    guideline_ids: list[str]
    guidelines: list[Citation]
    retrieved_guidelines: list[Citation] = Field(default_factory=list)


class Report(Model):
    results: list[MedicationResult | Result]
    issues: list[Issue] = Field(default_factory=list)
