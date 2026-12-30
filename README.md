# MedicalQualityV2

BW-Med 专业医学合理性质控子系统。上游按规则选定临床文书后，调用诊断、手术或用药工具。服务提供辅助质控，由临床人员复核。

## 架构与目录

`rule + documents → 请求校验及时间排序 → 字段索引 → 模型识别目标 → 按目标批次评价 → 引文核验及资料回填`

- app/main.py 组装 FastAPI，app/api/routes/ 按专业注册 HTTP 入口。app/mcp/ 定义并注册 MCP 工具。
- app/services/ 为三个专业提供独立服务入口。app/core/ 处理文书、字段索引、证据核验、上下文预算和共享质控流程。
- app/schemas/ 定义统一协议，app/prompts/ 分别维护公共和专业提示词。
- app/config.py 加载运行配置，configs/ 记录部署配置。app/llm/ 提供结构化模型调用。
- app/knowledge/medication/ 读取部署方提供的 Medicine 字典，精确优先，未命中时用 Dice 字符二元组召回。
- scripts/ 提供启动和评测。tests/unit/、tests/integration/ 及 tests/fixtures/ 分别存放单元测试、集成测试和最小合成样例。工程联测可使用仓库自带的 tests/fixtures。TestData 为服务器另外维护的病例集。

服务以规则和动态多文书为输入。两阶段模型调用共用请求级证据编号，由后端核验引文并还原原始路径。

## 环境与启动

Python 3.11+，在项目根目录执行。

```bash
uv sync
cp .env.example .env
# 编辑 LLM_BASE_URL、LLM_MODEL、LLM_API_KEY
bash scripts/run_api.sh
```

`LLM_BASE_URL` 填带 `/v1` 的接口根路径。默认只允许回环地址，远端模型需要显式配置 `ALLOW_EXTERNAL_LLM=true` 及相应数据调用授权。默认 `json_schema`，旧项目的 qwen3.8-27b 联测采用关闭 thinking 的兼容模式，可配置 `LLM_RESPONSE_FORMAT=json_object` 和 `LLM_ENABLE_THINKING=false`。药品目录默认为本项目的 `data/guidelines/Medicine/`，部署时也可用 `MEDICINE_DIR` 指定独立只读目录。以模型服务实际限制设置 `LLM_CONTEXT_TOKENS`、`LLM_OUTPUT_TOKENS`。HTTP 默认监听 `127.0.0.1:8011`。

## HTTP 与 MCP

```bash
curl -fsS http://127.0.0.1:8011/health
curl -fsS http://127.0.0.1:8011/qc/diagnosis \
  -H 'Content-Type: application/json' \
  -d '{"rule":{"rule_id":"R001","description":"评价入院贫血诊断依据"},"documents":[{"document_id":"DOC_0001","document_type":"admission_record","document_time":"2026-12-01T09:00:00+08:00","content":{"初步诊断":"贫血"}}]}'
```

同一请求结构可用于 `POST /qc/surgery` 和 `POST /qc/medication`。时间应带时区。文书类型为开放字符串，content 接收任意 JSON。同一请求内文书 ID 唯一，同一时刻的文书保持输入相对顺序。

`results` 包含 `target`、`qc_status`、`reason`、`target_sources`、`evidence`、`missing_information`。用药结果还包含实际采用的 `guideline_ids` 及回填的 `guidelines`。每条证据通过文书 ID、JSON Pointer 和原文定位，数字、布尔和空值引用为 JSON 标量字符串。路径唯一修复、丢弃的错误引文、模型异常等写入 `issues`。调用方应同时读取 `results` 与 `issues`，尤其需要区分无对象和模型无法完成识别的情形。

MCP 默认通过 stdio 提供 `diagnosis_qc`、`surgery_qc` 与 `medication_qc`。例如在支持 `mcpServers` 的客户端中配置：

```json
{"mcpServers":{"medicalquality-v2":{"command":"/bin/bash","args":["/home/zhangyuan/mywork/MedicalQualityV2/scripts/run_mcp.sh"]}}}
```

也可运行 `MCP_TRANSPORT=streamable-http bash scripts/run_mcp.sh`，默认回环端口 `8012`，路径 `/mcp`。具体客户端配置参见 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x)。

## HTTP 接口详细说明

| 方法 | 路径 | 功能 |
|---|---|---|
| GET | /health | 检查服务是否可达 |
| POST | /qc/diagnosis | 评价诊断依据及确定程度 |
| POST | /qc/surgery | 评价手术或操作的适应证及冲突 |
| POST | /qc/medication | 逐条评价用药依据、用法和患者相关风险 |

三个质控接口接收 application/json，质控类型由调用路径决定。启动后可在 /docs 查看交互式文档。

### 请求参数

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| rule.rule_id | string | 是 | 规则编号 |
| rule.description | string | 是 | 评价范围与判定要求 |
| documents | array | 是 | 当前规则关联的文书 |
| documents[].document_id | string | 是 | 请求内唯一的文书编号 |
| documents[].document_type | string | 是 | 文书类型标识 |
| documents[].document_time | string 或 null | 否 | ISO 8601 时间。缺失时排在有时间的文书之后 |
| documents[].content | JSON | 是 | 原始结构化正文 |

### 返回参数

| 字段                              | 类型            | 说明                                                                                           |
| ------------------------------- | ------------- | -------------------------------------------------------------------------------------------- |
| `results`                       | array         | 每个质控对象的评价结果，无结果时返回空数组                                                                        |
| `results[].target`              | string        | 诊断、手术或药品的原始名称                                                                                |
| `results[].qc_status`           | string        | `supported` 有依据、`contradicted` 存在明确冲突、`insufficient_evidence` 证据不足、`unable_to_assess` 无法可靠评价 |
| `results[].reason`              | string        | 当前对象的综合评价理由                                                                                  |
| `results[].suggestion`          | string 或 null | 针对冲突、缺失依据或评价障碍的复核建议，`supported` 时为 `null`                                                    |
| `results[].missing_information` | string[]      | 影响判断的待核对项，无则返回空数组                                                                            |
| `results[].target_sources`      | array         | 对象名称的原文出处，每项包含 `document_id`、`path`、`quote`                                                  |
| `results[].evidence`            | array         | 已核验证据，每项包含下表字段                                                                               |
| `results[].guideline_ids`       | string[]      | 仅用药接口返回，模型实际引用且通过归属校验的资料编号                                                                   |
| `results[].guidelines`          | array         | 仅用药接口返回，后端回填的完整资料，含 `guideline_id`、`name`、`source`、`version`、`entry`                         |
| `results[].retrieved_guidelines` | array | 仅用药接口返回，每条医嘱召回的全部完整资料。结合 `guideline_ids` 区分已引用和候选未引用 |
| `issues`                        | array         | 处理与核验提示，含 `code`，可附 `target_id`、`reference`、`guideline_id`、`evidence_id`。HTTP 200 时仍应检查此字段   |
|                                 |               |                                                                                              |

| results[].evidence`单条证据字段 | 类型            | 说明                                                                |
| ------------------------- | ------------- | ----------------------------------------------------------------- |
| `document_id`             | string        | 后端根据模型引用的短编号回填原始文书 ID                                             |
| `path`                    | string        | 后端回填原始 JSON Pointer，如 `/content/检验结果/0/结果`                        |
| `quote`                   | string        | 模型引用的原文，经后端与对应原始字段比对                                              |
| `relation`                | string        | 模型判断引文的作用。`supports` 提供支持依据，`contradicts` 提供明确反证，`context` 提供相关背景 |
| `reason`                  | string 或 null | 模型用一句话解释该引文与对象的关系，无需解释时返回 `null`                                  |

HTTP 422 表示请求结构校验失败。HTTP 200 时仍应检查 issues。没有相关对象时 results 为空，识别失败时 issues 会记录原因。

## 界面导览

在左侧选择质控类型、填写规则并选取文书。提交后在对应结果标签查看状态代码、理由和 AI 建议。点击对象行，在「证据明细」核对原文和字段路径。用药结果可展开已引用和候选药品资料。「核验提示」和「接口报文」用于排查处理异常。

## 开发测试页面

先启动后端，再在另一终端执行以下命令。

    uv sync --extra ui
    bash scripts/run_ui.sh

页面默认位于 127.0.0.1:7862，后端默认为 http://127.0.0.1:8011。可用 UI_PORT 和 MEDICAL_API_BASE_URL 修改。需要从本机打开时建立 SSH 转发。

    ssh -o ClearAllForwardings=no -L 7862:127.0.0.1:7862 GraphRAG

在浏览器访问 http://127.0.0.1:7862。选择诊断、手术或药品质控，编辑规则并加载 TestData 病例，可勾选文书子集或直接编辑文书 JSON。提交后查看对应结果页，点击对象行查看引文，选择资料编号查看完整药品资料。核验提示和实际接口报文各有标签页。

## 测试和评测

```bash
uv run pytest
uv run python -m scripts.evaluate_cases --case CASE_0001 --kind diagnosis \
  --rule-id R001 --rule '评价本次记录中诊断的医学依据'
```

`--case` 可重复，默认从 `TestData/cases` 按病例读取全部文书。通过可重复的 `--document-id` 或 `--document-type` 选取文书子集，同时指定时取交集。合成工程样例可加 `--data-root tests/fixtures`。评测直接调用 HTTP/MCP 所共享的服务，接口传输层由自动化测试验证。结果目录 `outputs/<kind>-*/` 保存实际请求、收到的模型原始响应、耗时、Token、核验异常、最终报告和统计。目录及文件默认仅运行账户可读写。

## 已知限制

- 默认保留全部文书。超预算时拆目标批次并在必要时降低药品候选数量。整组文书仍无法纳入上下文时明确返回处理限制。当前没有文书分段后二次聚合功能。
- 文书中的医学证据由模型解释。原文验证确认字符串和来源位置，药品验证确认编号归属。医学适用性及临床正确性需要人工审核。
- 字符召回可能引入近名异药；药品库来自既有抽取字典，部分条款可能存在 OCR 或年代适用性问题。知识库目录缺失时仍可开展审慎的病历证据评价。
- 当前为服务部署准备版本。连接医院环境时需由上游管理鉴权、授权与审计。本项目的工程通过率和引用通过率不代表临床准确率。

## 局域网部署

在受信任的局域网中运行 API 时，执行 API_HOST=0.0.0.0 bash scripts/run_api.sh。默认端口 8011，OpenAPI 调试页为 /docs。
开发前端使用 bash scripts/run_ui.sh，默认端口 7862，并通过 MEDICAL_API_BASE_URL 配置 API 地址。
公开仓库包含代码及合成测试样例。启用药品资料检索时，请通过 MEDICINE_DIR 指向有权使用的 *_QC.json 药品字典目录。缺少字典时，仍可基于文书生成辅助评价。模型密钥通过 .env 或进程环境注入，运行日志、模型联测记录和病例集留在部署环境。
