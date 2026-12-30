from app.schemas.document import Document
from app.schemas.request import Request, Rule
from app.schemas.result import Report
from app.services import diagnosis_service, medication_service, surgery_service


def diagnosis_qc(rule: Rule, documents: list[Document]) -> Report:
    """接收当前规则及相关结构化文书，仅评价规则内诊断的医学合理性，返回字段级证据。"""
    return diagnosis_service.evaluate(Request(rule=rule, documents=documents))


def surgery_qc(rule: Rule, documents: list[Document]) -> Report:
    """接收当前规则及相关结构化文书，仅评价规则内手术或操作的医学合理性，返回字段级证据。"""
    return surgery_service.evaluate(Request(rule=rule, documents=documents))


def medication_qc(rule: Rule, documents: list[Document]) -> Report:
    """接收当前规则及相关结构化文书，仅评价规则内用药的医学合理性，返回字段级证据和引用资料。"""
    return medication_service.evaluate(Request(rule=rule, documents=documents))
