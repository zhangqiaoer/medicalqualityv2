from app.core.qc_engine import get_medication_engine
from app.schemas.request import Request
from app.schemas.result import Report


def evaluate(request: Request, trace=None) -> Report:
    return get_medication_engine().run("medication", request, trace)
