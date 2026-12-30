import logging
import os
from time import perf_counter
from urllib.parse import urlsplit

import httpx

from app.config import positive
from app.core.context_manager import estimate_input_tokens
from .structured_output import dumps, strict_schema


logger = logging.getLogger("uvicorn.error")


class ModelFailure(Exception):
    def __init__(self, code, retryable=False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class Client:
    def __init__(self):
        self.base = os.getenv("LLM_BASE_URL", "").rstrip("/")
        self.model = os.getenv("LLM_MODEL", "")
        self.key = os.getenv("LLM_API_KEY", "EMPTY")
        self.context = positive("LLM_CONTEXT_TOKENS", 32768)
        self.output = positive("LLM_OUTPUT_TOKENS", 4096)
        self.timeout = positive("LLM_TIMEOUT_SECONDS", 90)
        self.mode = os.getenv("LLM_RESPONSE_FORMAT", "json_schema")

    def build(self, prompt, payload, schema):
        wire = strict_schema(schema)
        body = {
            "model": self.model, "temperature": 0, "max_tokens": self.output,
            "messages": [{"role": "system", "content": prompt},
                         {"role": "user", "content": dumps(payload)}],
        }
        ref = {"evidence_id": "E001", "quote": "字段原文"}
        if schema.__name__ == "Targets":
            example = {"targets": [{"name": "名称", "event_context": "事件状态与时间", "sources": [ref]}]}
        else:
            item = {"target_id": "T001", "qc_status": "insufficient_evidence", "reason": "评价理由",
                    "evidence": [{**ref, "relation": "context", "reason": None}], "missing_information": ["关键信息"],
                    "suggestion": "请核实缺失的关键依据。"}
            if schema.__name__ == "MedicationAssessments":
                item["guideline_ids"] = []
            example = {"results": [item]}
        body["messages"][0]["content"] += (
            "\n只返回实际任务结果的一个 JSON 对象，禁止外包数组及代码围栏。"
            "以下仅示范字段结构，替换所有示例值：" + dumps(example)
        )
        if self.mode == "json_object":
            body["response_format"] = {"type": "json_object"}
        else:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": schema.__name__, "strict": True, "schema": wire}}
        thinking = os.getenv("LLM_ENABLE_THINKING", "").lower()
        if thinking in {"true", "false"}:
            options = {"enable_thinking": thinking == "true"}
            if os.getenv("LLM_THINKING_FIELD") == "chat_template_kwargs":
                body["chat_template_kwargs"] = options
            else:
                body.update(options)
        return body

    def complete(self, prompt, payload, schema, trace):
        body = self.build(prompt, payload, schema)
        estimate = estimate_input_tokens(body)
        event = {"estimated_input_tokens": estimate}
        if trace is not None:
            event["request"] = body
            trace.append(event)
        started = perf_counter()
        try:
            if estimate + self.output > self.context:
                event["context_limit_source"] = "local_budget"
                logger.warning("Local model context budget exceeded: estimated input=%d, reserved output=%d, budget=%d",
                               estimate, self.output, self.context)
                raise ModelFailure("context_limit")
            if not self.model or not self.base:
                raise ModelFailure("model_not_configured")
            host = urlsplit(self.base).hostname
            if host not in {"127.0.0.1", "::1", "localhost"} and os.getenv(
                "ALLOW_EXTERNAL_LLM", ""
            ).lower() != "true":
                raise ModelFailure("external_model_disabled")
            with httpx.Client(timeout=self.timeout, trust_env=False) as client:
                response = client.post(self.base + "/chat/completions",
                                       headers={"Authorization": "Bearer " + self.key}, json=body)
            event["http_status"] = response.status_code
            if trace is not None and response.is_error:
                event["response"] = response.text
            if response.is_error:
                error = response.text.lower()
                if response.status_code in {400, 413, 422} and (
                    response.status_code == 413 or any(word in error for word in
                    ("context_length", "maximum context", "context window", "too many tokens"))
                ):
                    event["context_limit_source"] = "model_service"
                    logger.warning("Model service rejected context length (HTTP %d)", response.status_code)
                    raise ModelFailure("context_limit")
                raise ModelFailure("model_http_error",
                                   response.status_code == 429 or response.status_code >= 500)
            raw = response.json()
            event["response"] = raw
            event["usage"] = raw.get("usage") or {}
            choice = raw["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelFailure("model_output_limit")
            return schema.model_validate_json(choice["message"]["content"])
        except ModelFailure as exc:
            event["error"] = exc.code
            raise
        except httpx.RequestError as exc:
            event["error"] = "model_transport_error"
            event["transport_type"] = type(exc).__name__
            logger.warning("Model transport failure (%s) after %.1fs",
                           event["transport_type"], perf_counter() - started)
            raise ModelFailure(event["error"], retryable=True) from exc
        except (ValueError, AttributeError, TypeError, KeyError, IndexError) as exc:
            event["error"] = "model_invalid_output"
            raise ModelFailure(event["error"], retryable=True) from exc

        finally:
            event["seconds"] = perf_counter() - started
