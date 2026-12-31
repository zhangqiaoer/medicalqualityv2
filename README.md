# MedicalQualityV2

BW-Med 专业医学合理性质控子系统。上游按规则选定临床文书后，调用诊断、手术或用药接口；系统结合病历上下文与本地药品知识库输出质控结论、证据出处及 AI 修改建议，供临床人员复核。

- 本地入口：[Gradio 调试页](http://127.0.0.1:7862/) · [Swagger 接口文档](http://127.0.0.1:8011/docs) · [健康检查](http://127.0.0.1:8011/health)

---

## 架构与目录

核心链路：`rule + documents → 请求校验与时间排序 → 字段索引 → 阶段一：目标识别 → 阶段二：分批评价 → 引文核验与资料回填`

```text
MedicalQualityV2/
├── app/
│   ├── main.py                         FastAPI 入口，注册 /qc/* 与 /health 路由
│   ├── config.py                       运行配置加载（LLM、Token 预算、药品目录等）
│   ├── api/routes/                     diagnosis / surgery / medication HTTP 路由
│   ├── mcp/                            MCP 工具定义与服务入口（stdio / streamable-http）
│   ├── services/                       三专业独立服务编排
│   ├── core/                           文书预处理、字段索引、证据核验、上下文预算与质控引擎
│   ├── schemas/                        请求、目标、评价、证据与报告 Pydantic 模型
│   ├── prompts/                        公共及诊断/手术/药品专用提示词
│   ├── llm/                            OpenAI 兼容客户端（strict JSON Schema 与重试）
│   └── knowledge/medication/           Medicine 字典检索（精确优先 + Dice 二元组召回）
├── frontend/                           Gradio 调试页面（通过 HTTP 调用后端）
├── configs/                            部署配置
├── scripts/                            启动脚本（run_api.sh / run_ui.sh / run_mcp.sh）与评测工具
├── tests/                              unit / integration 测试与 fixtures 合成样例
└── docs/assets/                        README 界面展示截图
```

---

## 界面预览

> 截图来自本地测试页，字段以当前接口定义为准。左侧选择质控类型、填写规则并选取文书；提交后在对应结果页查看状态、理由和 AI 建议，点击对象行可在「证据明细」核对原文与字段路径。

### 1. 页面总览

<img src="docs/assets/overview.png" width="100%" alt="页面总览" />

### 2. 请求编辑与文书选择

支持从病例集加载文书子集，或直接在页面中编辑结构化文书 JSON 发起调试：

<img src="docs/assets/request-editor.png" width="60%" alt="请求编辑与文书选择" />

### 3. 诊断质控（`/qc/diagnosis`）

<img src="docs/assets/diagnosis.png" width="100%" alt="诊断质控" />

### 4. 手术质控（`/qc/surgery`）

<img src="docs/assets/surgery.png" width="100%" alt="手术质控" />

### 5. 药品质控与资料追溯（`/qc/medication`）

展示每条医嘱的合理性判断、理由与 AI 建议：

<img src="docs/assets/medication.png" width="100%" alt="药品质控" />

展开查看已引用的药品资料与召回的候选资料编号：

<img src="docs/assets/medication-citations.png" width="75%" alt="药品质控引用资料" />

点击资料编号可查看完整药品说明书原文（来源、版本、适应症、用法用量、禁忌等）：

<img src="docs/assets/medication-reference.png" width="75%" alt="药品说明书原文" />

### 6. 证据明细追溯

点击任意质控对象行，可在「证据明细」中核对原文摘录、作用关系（`supports` / `contradicts` / `context`）及后端回填的 JSON Pointer 路径：

<img src="docs/assets/evidence.png" width="75%" alt="证据明细" />

---

## 接口处理流程

```mermaid
flowchart TD
    A["HTTP 或 MCP：规则与结构化文书"] --> B["校验请求、排序、建立短证据编号"]
    B --> C["阶段一：识别规则涉及的对象"]
    C --> D["核验对象名称和来源"]
    D --> E{"有可评价对象？"}
    E -->|无| F["返回空 results 和处理提示"]
    E -->|有| G{"用药质控？"}
    G -->|是| H["精确药名优先；未命中时字符召回，再展开来源"]
    H --> I["阶段二：分批评价，复用同一证据索引"]
    G -->|否| I
    I --> J["校验目标编号、引文和药品资料归属"]
    J --> K["回填原文路径、组装 results 与 issues"]
```

两个阶段共享同一份文书与短证据编号：模型仅返回短编号和引文，后端校验后回填 `document_id` 与 JSON Pointer `path`；用药资料同时区分全部召回候选与通过归属校验的实际引用。

---

## 快速启动与部署

### 1. 环境准备与后端 API

Python 3.11+，在项目根目录执行：

```bash
uv sync
cp .env.example .env
# 编辑 LLM_BASE_URL、LLM_MODEL、LLM_API_KEY
bash scripts/run_api.sh
```

- **模型配置**：`LLM_BASE_URL` 填带 `/v1` 的根路径；远端模型需显式配置 `ALLOW_EXTERNAL_LLM=true`。兼容关闭 thinking 的模式可设 `LLM_RESPONSE_FORMAT=json_object`、`LLM_ENABLE_THINKING=false`。
- **药品目录**：默认读取 `data/guidelines/Medicine/`，部署时可通过 `MEDICINE_DIR` 指定独立只读目录。
- **局域网访问**：API 默认监听 `127.0.0.1:8011`，在受信任局域网开放访问可执行：
  ```bash
  API_HOST=0.0.0.0 bash scripts/run_api.sh
  ```

### 2. 开发测试页面（Gradio）

先启动后端，再在另一终端执行：

```bash
uv sync --extra ui
bash scripts/run_ui.sh
```

页面默认监听 `127.0.0.1:7862`（可通过 `UI_HOST=0.0.0.0`、`UI_PORT`、`MEDICAL_API_BASE_URL` 调整）。如需从本地浏览器访问远端服务，可建立 SSH 转发：

```bash
ssh -o ClearAllForwardings=no -L 7862:127.0.0.1:7862 GraphRAG
```

### 3. MCP 服务

MCP 默认通过 stdio 提供 `diagnosis_qc`、`surgery_qc` 与 `medication_qc` 工具，可在支持 `mcpServers` 的客户端中配置：

```json
{
  "mcpServers": {
    "medicalquality-v2": {
      "command": "/bin/bash",
      "args": ["/home/zhangyuan/mywork/MedicalQualityV2/scripts/run_mcp.sh"]
    }
  }
}
```

也支持 HTTP 模式：`MCP_TRANSPORT=streamable-http bash scripts/run_mcp.sh`（默认回环端口 `8012`，路径 `/mcp`，详见 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x)）。

---

## HTTP 接口说明

| 方法 | 路径 | 功能 |
|---|---|---|
| `GET` | `/health` | 检查服务是否可达 |
| `POST` | `/qc/diagnosis` | 评价诊断依据及确定程度 |
| `POST` | `/qc/surgery` | 评价手术或操作的适应证及冲突 |
| `POST` | `/qc/medication` | 逐条评价用药依据、用法和患者相关风险 |

### 调用示例

```bash
curl -fsS http://127.0.0.1:8011/health

curl -fsS http://127.0.0.1:8011/qc/diagnosis \
  -H 'Content-Type: application/json' \
  -d '{"rule":{"rule_id":"R001","description":"评价入院贫血诊断依据"},"documents":[{"document_id":"DOC_0001","document_type":"admission_record","document_time":"2026-12-01T09:00:00+08:00","content":{"初步诊断":"贫血"}}]}'
```

同一请求结构可用于 `POST /qc/surgery` 和 `POST /qc/medication`（时间应带时区，`document_id` 在单次请求内唯一）。

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `rule.rule_id` | string | 是 | 规则编号 |
| `rule.description` | string | 是 | 评价范围与判定要求 |
| `documents` | array | 是 | 当前规则关联的文书 |
| `documents[].document_id` | string | 是 | 请求内唯一的文书编号 |
| `documents[].document_type` | string | 是 | 文书类型标识（开放字符串） |
| `documents[].document_time` | string \| null | 否 | ISO 8601 时间，缺失时排在有时间文书之后 |
| `documents[].content` | JSON | 是 | 原始结构化正文 |

### 返回参数

| 字段 | 类型 | 说明 |
|---|---|---|
| `results` | array | 每个质控对象的评价结果，无结果时返回空数组 |
| `results[].target` | string | 诊断、手术或药品的原始名称 |
| `results[].qc_status` | string | `supported` 有依据 / `contradicted` 存在明确冲突 / `insufficient_evidence` 证据不足 / `unable_to_assess` 无法可靠评价 |
| `results[].reason` | string | 当前对象的综合评价理由 |
| `results[].suggestion` | string \| null | 针对冲突、缺失依据或评价障碍的复核建议（`supported` 时为 `null`） |
| `results[].missing_information` | string[] | 影响判断的待核对项，无则返回空数组 |
| `results[].target_sources` | array | 对象名称原文出处，每项含 `document_id`、`path`、`quote` |
| `results[].evidence` | array | 已核验证据列表，字段见下表 |
| `results[].guideline_ids` | string[] | 仅用药接口返回，模型实际引用且通过归属校验的资料编号 |
| `results[].guidelines` | array | 仅用药接口返回，后端回填的完整资料（含 `guideline_id`、`name`、`source`、`version`、`entry`） |
| `results[].retrieved_guidelines` | array | 仅用药接口返回，每条医嘱召回的全部完整资料，结合 `guideline_ids` 区分已引用与未引用 |
| `issues` | array | 处理与核验提示（含 `code`，可附 `target_id`、`reference`、`guideline_id`、`evidence_id`） |

**`results[].evidence` 单条证据字段：**

| 字段 | 类型 | 说明 |
|---|---|---|
| `document_id` | string | 后端根据短编号回填的原始文书 ID |
| `path` | string | 后端回填的 JSON Pointer 路径（如 `/content/检验结果/0/结果`） |
| `quote` | string | 模型引用的原文片段（经后端与原始字段比对） |
| `relation` | string | `supports`（支持依据）/ `contradicts`（明确反证）/ `context`（相关背景） |
| `reason` | string \| null | 一句话解释该引文与对象的关系，无需解释时为 `null` |

> HTTP `422` 表示请求结构校验失败；HTTP `200` 时调用方仍应检查 `issues`，以区分“无目标对象”和“模型识别失败”。

---

## 测试与评测

```bash
# 离线自动化回归测试（Mock LLM）
uv sync --locked
uv run pytest -q

# 使用仓库自带合成样例执行真实模型联测
uv run python -m scripts.evaluate_cases --data-root tests/fixtures \
  --case CASE_0001 --kind diagnosis --rule-id SYN-001 \
  --rule '仅评价入院记录中的缺铁性贫血诊断依据'
```

- `--case` 可重复；默认从 `TestData/cases` 读取病例，可通过 `--document-id` 或 `--document-type` 过滤文书子集。
- 评测输出保存在 `outputs/<kind>-*/`，包含实际请求、模型原始响应、耗时、Token、核验异常及 `summary.json`。

| 测试维度 | 覆盖重点 |
|---|---|
| 请求与文书索引 | 唯一文书编号、时间排序、嵌套 JSON 和数组路径 |
| 证据链 | 同名不同事件独立处理、跨文书引文回填、无效短编号及原文不匹配记录到 `issues` |
| 用药资料 | 精确及相似召回、候选归属验证、完整资料回填 |
| 异常处理 | 模型响应失败、重试与上下文超限 |
| 接口一致性 | FastAPI 与 MCP 对同一请求返回一致结构 |

---

## 已知限制

- **上下文预算**：默认保留全部文书，超预算时拆目标批次并按需降低药品候选数量；整组文书仍超限时会明确返回处理限制。
- **临床复核**：原文验证仅确认字符串和来源位置，药品验证仅确认编号归属；医学适用性及临床正确性需由临床人员人工审核。
- **药品字典**：字符召回可能引入近名异药；部分历史字典条目可能存在 OCR 或年代适用性问题。
- **安全与权限**：本仓库为服务部署版本，接入医院环境时需由上游管理鉴权、授权与审计；模型密钥通过 `.env` 注入，运行日志与病例集留在部署环境。

[完整接口文档与 40 类文书样例](docs/api.md)
