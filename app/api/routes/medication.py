from fastapi import APIRouter

from app.schemas.request import Request
from app.schemas.result import Report
from app.services import medication_service

router = APIRouter()


@router.post("/qc/medication")
def medication(request: Request) -> Report:
    return medication_service.evaluate(request)
