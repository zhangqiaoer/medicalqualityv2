from fastapi import APIRouter

from app.schemas.request import Request
from app.schemas.result import Report
from app.services import surgery_service

router = APIRouter()


@router.post("/qc/surgery")
def surgery(request: Request) -> Report:
    return surgery_service.evaluate(request)
