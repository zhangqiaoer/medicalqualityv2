"""Developer UI for the three V2 HTTP endpoints."""
import json
import os
from html import escape
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

import gradio as gr
import httpx
from pydantic import ValidationError

from app.config import ROOT, positive
from app.schemas.request import Request
from app.schemas.result import Report
from scripts.evaluate_cases import load_case

API_BASE = os.getenv("MEDICAL_API_BASE_URL", "http://127.0.0.1:8011").rstrip("/")
UI_DIR = Path(__file__).resolve().parent
LOGO = UI_DIR / "assets/pku-logo.png"
KINDS = {"诊断质控": "diagnosis", "手术质控": "surgery", "药品质控": "medication"}
RULES = {
    "diagnosis": "评价文书中诊断及其确定程度是否有医学依据。",
    "surgery": "评价文书中手术或操作的医学适应证及重要反对证据。",
    "medication": "评价文书中用药的适应证、已记录用法及患者相关风险。",
}
DATA_ROOT = ROOT / "TestData"


def case_choices():
    return [path.name for path in sorted((DATA_ROOT / "cases").glob("CASE_*")) if path.is_dir()]


def load_documents(case):
    if not case:
        raise gr.Error("请选择病例。")
    try:
        docs = load_case(DATA_ROOT, case)
    except (ValueError, OSError) as exc:
        raise gr.Error("病例文书读取失败，请核对数据协议。") from exc
    values = {doc.document_id: doc.model_dump(mode="json") for doc in docs}
    choices = [(f"{doc.document_id} · {doc.document_type}", doc.document_id) for doc in docs]
    return values, gr.update(choices=choices, value=list(values)), document_json(values, list(values))


def document_json(values, selected):
    return json.dumps([values[key] for key in selected], ensure_ascii=False, indent=2)


def build_request(rule_id, rule, raw):
    return Request.model_validate_json(
        json.dumps({"rule": {"rule_id": rule_id, "description": rule}, "documents": json.loads(raw)})
    )


EXTRACTION_MESSAGES = {
    "extraction_context_limit": "文书总量超过模型上下文预算，未能识别质控对象。可减少文书范围后重试。",
    "extraction_model_not_configured": "后端尚未配置模型，未能识别质控对象。",
    "extraction_external_model_disabled": "后端未启用外部模型调用，未能识别质控对象。",
    "extraction_model_transport_error": "模型连接失败或超时，未能识别质控对象。",
    "extraction_model_http_error": "模型服务返回错误，未能识别质控对象。",
    "extraction_model_invalid_output": "模型输出格式校验失败，未能识别质控对象。",
    "extraction_model_output_limit": "模型输出达到长度上限，未能识别质控对象。",
}


def suggestion_text(result):
    if not result:
        return ""
    return result.get("suggestion") or (
        "有依据，无需复核建议" if result.get("qc_status") == "supported" else "未返回 AI 建议"
    )


def render_report(report):
    rows = []
    detail = {}
    for number, result in enumerate(report.results, 1):
        rows.append([number, result.target, result.qc_status,
                     suggestion_text(result.model_dump()), result.reason, "\n".join(result.missing_information), "、".join(
                         f"{item.name}（{item.guideline_id}）" for item in getattr(result, "guidelines", []))])
        detail[str(number)] = result.model_dump(mode="json")
    status = f"评价对象 {len(rows)} 个 · 核验及处理提示 {len(report.issues)} 条"
    extraction = next((item.code for item in report.issues if item.code.startswith("extraction_")), None)
    if extraction:
        status = EXTRACTION_MESSAGES.get(extraction, "质控对象识别未完成。") + f"（{extraction}）"
    elif not rows and report.issues:
        status = "没有可返回的质控对象，请查看「核验提示」。"
    elif not rows:
        status = "未发现符合当前规则的质控对象。"
    return status, rows, detail, [item.model_dump(mode="json") for item in report.issues]


def run(kind, rule_id, rule, raw):
    try:
        request = build_request(rule_id, rule, raw)
    except (ValidationError, json.JSONDecodeError) as exc:
        raise gr.Error("请求格式无效，请检查规则、文书 ID、时间和 JSON。") from exc
    sent = request.model_dump(mode="json")
    try:
        with httpx.Client(timeout=positive("UI_REQUEST_TIMEOUT", 300), trust_env=False) as client:
            response = client.post(f"{API_BASE}/qc/{kind}", json=sent)
            response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise gr.Error(f"质控接口返回 HTTP {exc.response.status_code}。") from exc
    except httpx.RequestError as exc:
        raise gr.Error("无法连接质控接口或请求超时。") from exc
    try:
        report = Report.model_validate_json(response.content)
    except ValidationError as exc:
        raise gr.Error("后端返回内容不符合质控协议。") from exc
    status, rows, details, issues = render_report(report)
    choices = [(f"{key} · {item['target']}", key) for key, item in details.items()]
    first = next(iter(details), None)
    counts = (("临床目标", len(rows)), ("已核验引文", sum(len(item.evidence) for item in report.results)),
              ("待复核对象", sum(item.qc_status != "supported" for item in report.results)),
              ("核验提示", len(issues)))
    metrics = '<div class="icd-extract-counts">' + "".join(
        f"<div><b>{count}</b><span>{label}</span></div>" for label, count in counts
    ) + "</div>"
    return (status, rows, details, issues, sent, report.model_dump(mode="json"), gr.Tabs(selected=kind),
            gr.update(choices=choices, value=first), *select_target(details, first), metrics)


def select_target(details, number):
    result = details.get(number, {})
    cited = {entry["guideline_id"]: entry for entry in result.get("guidelines", [])}
    candidates = {entry["guideline_id"]: entry for entry in result.get("retrieved_guidelines", [])}
    citations = {**cited, **candidates}
    choices = [
        (f"{entry['name']} · {key} · {'已引用' if key in cited else '候选（未引用）'}", key)
        for key, entry in citations.items()
    ]
    relations = {"supports": "支持", "contradicts": "反对", "context": "背景"}
    sources = [[item["document_id"], item["path"], item["quote"]]
               for item in result.get("target_sources", [])]
    evidence = [[relations.get(item["relation"], item["relation"]), item["document_id"],
                 item["path"], item["quote"], item.get("reason") or ""]
                for item in result.get("evidence", [])]
    selected = next(iter(citations), None)
    return (suggestion_text(result), sources, evidence, citations,
            gr.update(choices=choices, value=selected), citations.get(selected))


def select_row(details, evt: gr.SelectData):
    number = str(evt.index[0] + 1)
    return gr.update(value=number), *select_target(details, number), gr.Tabs(selected="evidence")


def build_ui():
    with gr.Blocks(title="病历内容与证据质控", fill_width=True) as demo:
        document_state = gr.State({})
        gr.HTML(
            '<header class="icd-topbar"><div class="icd-brand">'
            f'<img class="icd-brand-logo" src="gradio_api/file={escape(str(LOGO), quote=True)}" alt="北京大学标志">'
            '<div><strong>病历质量与证据核查</strong><small>MEDICAL QUALITY · EVIDENCE REVIEW</small>'
            '</div></div><div class="icd-top-status"><strong>医学合理性质控 · V2</strong>'
            '<span>诊断证据　·　手术证据　·　药品证据</span>'
            '<span>结构化文书 · 来源可追溯</span></div></header>', elem_id="icd-header"
        )
        with gr.Column(elem_id="icd-workspace"):
            gr.HTML('<div class="icd-intro"><small class="icd-eyebrow">CLINICAL RECORD REVIEW</small>'
                    '<h1>病历内容与证据质控</h1><p>选择质控任务和关联文书，查看医学评价及证据来源。</p></div>')
            with gr.Row(elem_classes=["icd-layout"]):
                with gr.Column(scale=4, min_width=330, elem_classes=["icd-card", "icd-input-card"]):
                    gr.HTML('<div class="icd-card-title"><strong>病例输入</strong></div>')
                    kind = gr.Radio(list(KINDS), value="诊断质控", label="质控类型")
                    rule_id = gr.Textbox(value="DEBUG-001", label="规则编号")
                    rule = gr.Textbox(value=RULES["diagnosis"], label="规则与判定要求", lines=2)
                    with gr.Row():
                        case = gr.Dropdown(case_choices(), label="病例")
                        load = gr.Button("加载样例")
                    selected = gr.Dropdown([], multiselect=True, label="文书子集")
                    with gr.Row(elem_classes=["icd-buttons"]):
                        submit = gr.Button("开始质控", variant="primary")
                    raw = gr.Code(value="[]", language="json", label="文书 JSON · 可编辑",
                                  lines=12, max_lines=12, elem_id="case-editor")
                with gr.Column(scale=7, min_width=450, elem_classes=["icd-card", "icd-results"]):
                    gr.HTML('<div class="icd-card-title"><strong>质控结果</strong></div>')
                    status = gr.Textbox(label="执行结果", interactive=False)
                    metrics = gr.HTML()
                    with gr.Tabs(selected="diagnosis") as tabs:
                        tables = {}
                        for label, name in KINDS.items():
                            with gr.Tab(label, id=name):
                                tables[name] = gr.Dataframe(
                                    headers=["序号", "对象", "状态代码", "AI 建议", "评价理由", "待核对项", "引用外部资料"],
                                    interactive=False, wrap=True)
                        with gr.Tab("核验提示", id="issues"):
                            issues = gr.JSON()
                        with gr.Tab("证据明细", id="evidence"):
                            target = gr.Dropdown([], label="查看对象证据")
                            advice = gr.Textbox(label="AI 建议", interactive=False)
                            source_rows = gr.Dataframe(
                                label="对象名称来源", headers=["文书编号", "字段路径", "原文"],
                                interactive=False, wrap=True, max_height=260)
                            evidence = gr.Dataframe(
                                label="已核验证据", headers=["证据关系", "文书编号", "字段路径", "原文", "证据解释"],
                                interactive=False, wrap=True, max_height=420)
                        with gr.Tab("接口报文", id="payload"):
                            sent = gr.JSON(label="HTTP 请求", elem_classes=["scroll-json"])
                            received = gr.JSON(label="HTTP 响应", elem_classes=["scroll-json"])
                    with gr.Column(visible=False) as medicine_panel:
                        citation = gr.Dropdown([], label="药品资料（已引用与候选）")
                        medicine = gr.JSON(label="完整药品资料", elem_classes=["scroll-json"])
        details = gr.State({})
        citations = gr.State({})
        load.click(load_documents, case, [document_state, selected, raw])
        selected.input(document_json, [document_state, selected], raw)
        kind.input(lambda label: (RULES[KINDS[label]], gr.Tabs(selected=KINDS[label])),
                   kind, [rule, tabs])

        def submit_selected(label, rule_id, description, documents):
            name = KINDS[label]
            outcome = run(name, rule_id, description, documents)
            state, rows, *rest = outcome
            return state, *(rows if key == name else [] for key in tables), *rest, gr.update(visible=name == "medication")

        outputs = [status, *tables.values(), details, issues, sent, received, tabs,
                   target, advice, source_rows, evidence, citations, citation, medicine, metrics, medicine_panel]
        submit.click(submit_selected, [kind, rule_id, rule, raw], outputs)
        target.input(select_target, [details, target], [advice, source_rows, evidence, citations, citation, medicine], queue=False, show_progress="hidden")
        for table in tables.values():
            table.select(select_row, details, [target, advice, source_rows, evidence, citations, citation, medicine, tabs], queue=False, show_progress="hidden")
        citation.input(lambda records, key: records.get(key), [citations, citation], medicine, queue=False, show_progress="hidden")
    return demo


if __name__ == "__main__":
    build_ui().launch(server_name=os.getenv("UI_HOST", "0.0.0.0"), server_port=positive("UI_PORT", 7862), share=False,
                      css_paths=str(UI_DIR / "styles.css"), allowed_paths=[str(LOGO)])
