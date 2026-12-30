from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

Text = Annotated[str, Field(min_length=1, pattern=r"\S")]
Kind = Literal["diagnosis", "surgery", "medication"]
Status = Literal["supported", "contradicted", "insufficient_evidence", "unable_to_assess"]
Relation = Literal["supports", "contradicts", "context"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")
