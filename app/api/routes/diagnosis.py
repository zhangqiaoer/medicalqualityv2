from fastapi import APIRouter

from app.schemas.request import Request
from app.schemas.result import Report
from app.services import diagnosis_service

router = APIRouter()


@router.post("/qc/diagnosis")
def diagnosis(request: Request) -> Report:
    return diagnosis_service.evaluate(request)
