# Contoso Travel Policy & Expense Concierge (`travel-concierge-af`)

基于 [《Microsoft Agent Framework 快速入门与功能详细配置手册》](../microsoft-agent-framework-manual.zh-CN.md) 实现的 **Microsoft Agent Framework 多智能体分诊路由（Handoff Triage Routing）** 实战项目，托管运行在 **Microsoft Foundry Agent Service (Responses Protocol v2.0.0)**。

## 核心架构与特性覆盖

本项目在 [`src/agent-framework-agent-with-local-tools-responses/`](src/agent-framework-agent-with-local-tools-responses/) 中完整实现了手册的核心功能模块与 **多智能体 Handoff 分诊路由编排**：

1. **多智能体 Handoff 分诊路由编排 (`HandoffBuilder` + `agent-framework-orchestrations`)**：
   - **`triage_agent`（差旅总台分诊路由专家）**：识别员工诉求并调用生成的 `handoff_to_*` 工具动态路由至三位专科专家，同时挂载 `@agent_middleware` 合规护栏在入口拦截违规请求。
   - **`domestic_specialist`（中国境内差旅政策专家）**：专精《规定》第二条（人民币 RMB 一线/常规城市住宿与 120/180 元餐饮标准），挂载 `calculate_travel_allowance` 工具与 `TravelPolicyContextProvider`。
   - **`overseas_specialist`（海外差旅与机票政策专家）**：专精《规定》第三条（美元 USD 高消费/标准城市标准与 6 小时航程舱位规定），挂载 `calculate_travel_allowance` 工具与 `TravelPolicyContextProvider`。
   - **`audit_specialist`（财务报销合规审计专家 · `HarnessAgent`）**：基于 `create_harness_agent` 构建，内置 `TodoProvider`（待办拆解 `todos_add` / `todos_complete`）、`AgentModeProvider(default_mode="execute")`、`FileMemoryProvider`（审计备忘录 `audit_summary.md` 持久化）、`FileAccessProvider`（会话级隔离工作区）与 128K `ContextWindowCompactionStrategy` 自动上下文压缩，专精《规定》第四条与第五条合规审计。
2. **`FoundryChatClient` + `DefaultAzureCredential`**：无密钥 RBAC 身份认证直连 Microsoft Foundry 项目与 `gpt-5-mini` 部署。
3. **Function Tools (`@tool`)**：`calculate_travel_allowance` 与 `evaluate_reimbursement_claim` 强类型工具。
4. **Microsoft Foundry IQ 智能体知识库检索 (`FoundryIQPolicyContextProvider` 继承 `AzureAISearchContextProvider`)**：
   - 使用 `agent-framework-azure-ai-search` 的 `AzureAISearchContextProvider(mode="agentic")`，直连 Azure AI Search 知识库 **`contoso-travel-policy-kb`**（底层绑定知识源 `contoso-travel-policy-ks` 与向量索引 `contoso-travel-policy-idx`，采用 3072 维 `text-embedding-3-large` 向量化 + `gpt-5-mini` 多跳子查询规划 + L2 语义重排）。
   - 每次推理前自动执行 Foundry IQ Agentic Retrieval，返回精准制度切片与结构化溯源引用（`contoso-policy-2026-art-01` ~ `art-05` 及 `reranker_score`），并具备本地 `travel-policy.txt` 离线优雅降级能力。
   - 提供 [`setup_foundry_iq.py`](src/agent-framework-agent-with-local-tools-responses/setup_foundry_iq.py) 一键初始化索引、入库《Contoso 员工差旅报销管理规定（2026 版）》5 大条款、创建 Knowledge Source 与 Knowledge Base。
5. **Microsoft Foundry Memory 跨会话长期记忆 (`ContosoFoundryMemoryProvider` 继承 `FoundryMemoryProvider`)**：
   - 使用 `agent_framework.foundry` 的 `FoundryMemoryProvider`，直连 Microsoft Foundry Memory Store **`contoso-travel-memory-store`**（底层由 `gpt-5-mini` 记忆抽取与合并 + `text-embedding-3-large` 向量检索驱动，开启 `user_profile_enabled=True`、`chat_summary_enabled=True`、`procedural_memory_enabled=True`）。
   - 按 `scope="employee_zhangwei"` 隔离存储与召回员工长期差旅档案（工号 `EMP-2026-089`、部门 `Cloud Engineering`、直属经理李娜、部门总监王强、分管副总裁陈明、已获批深圳驻场特批单 `#EXC-2026-089` 餐饮上限 180 RMB/天、靠近地铁无烟房偏好）。
   - 提供 [`setup_foundry_memory.py`](src/agent-framework-agent-with-local-tools-responses/setup_foundry_memory.py) 一键创建并预置 Foundry Memory Store 员工记忆档案。
6. **OpenTelemetry + Application Insights 全链路可观测性 (`configure_foundry_observability` + `ContosoSpanRecorder` + Custom Spans)**：
   - 基于 `agent_framework.observability.configure_otel_providers` 与 `AzureMonitorTraceExporter`，自动通过 `AIProjectClient.telemetry.get_application_insights_connection_string()` 无密钥动态发现并绑定 Foundry 项目关联的 Application Insights 实例。
   - 同时捕获标准 `gen_ai.*` OpenTelemetry Spans（`invoke_agent`、`chat`、`execute_tool`、`invoke_workflow`）与自定义业务 Spans（`foundry_iq.agentic_retrieve`、`foundry_memory.recall`、`middleware.tool_audit`、`middleware.compliance_guardrail`）。
7. **多模态发票/水单视觉识别审计 (`build_multimodal_receipt_message` + `Content.from_data`) & Foundry 原生托管工具 (`CodeInterpreterTool`)**：
   - 支持直接传入增值税发票/差旅水单图片（`sample_receipts/shenzhen_trip_receipt.png`），由 `triage_agent` 自动分诊至 `audit_specialist`（`HarnessAgent`），利用 `gpt-5-mini` Vision 提取票面要素并联动 Foundry IQ + Foundry Memory 完成端到端合规审计。
   - 提供 `create_code_interpreter_analyst_agent()`，集成 `FoundryChatClient.get_code_interpreter_tool()` 云端 Python 沙箱工具执行多币种汇率换算与部门差旅预算精算。
8. **双层中间件管道 (`@agent_middleware` + `@function_middleware`)**：
   - `compliance_guardrail_middleware`：兼容流式（`ResponseStream`）与非流式（`AgentResponse`），识别并短路拦截“拆分发票/假发票”等违规请求。
   - `tool_audit_middleware`：记录每次工具调用的参数、耗时并导出自定义 OpenTelemetry Span。
9. **Foundry Hosted Agent 托管服务 (`ResponsesHostServer` + `HandoffTriageAgent`)**：在 [`main.py`](src/agent-framework-agent-with-local-tools-responses/main.py) 中将 Handoff 多智能体工作流封装为符合 OpenAI Responses Protocol `v2.0.0` 的服务端点。
10. **全特性本地演示 CLI ([`showcase_cli.py`](src/agent-framework-agent-with-local-tools-responses/showcase_cli.py))**：一键验证 11 大场景：流式输出、`AgentSession` 多轮序列化恢复、Pydantic 结构化输出（`response_format`）、中间件合规拦截、Human-in-the-Loop 工具审批（`approval_mode="always_require"`）、`WorkflowBuilder` + `@executor` 确定性图工作流、`HandoffBuilder` + `HarnessAgent` 多智能体分诊路由编排、**Foundry IQ + Foundry Memory 联合跨会话长期记忆召回**、**多模态发票图片视觉识别审计 (`Content.from_data`) + Foundry Code Interpreter 云端沙箱精算**，以及 **OpenTelemetry + Application Insights 全链路 Span 验证**。

---

## 混合编排架构图（`HandoffBuilder` 分诊路由 + `HarnessAgent` 重装专家）

```mermaid
flowchart TB
    User["员工 / Responses API 请求"] --> Host["ResponsesHostServer + HandoffTriageAgent<br/>(main.py:483-539)"]
    Host --> Guard["@agent_middleware 合规护栏<br/>(compliance_guardrail_middleware)"]
    Guard --> Triage["triage_agent（差旅总台分诊专家）<br/>普通 Agent + require_per_service_call_history_persistence=True"]

    Triage -->|handoff_to_domestic_specialist| Dom["domestic_specialist（境内差旅专家）<br/>普通 Agent + FoundryIQPolicyContextProvider + @tool"]
    Triage -->|handoff_to_overseas_specialist| Ovs["overseas_specialist（海外与机票专家）<br/>普通 Agent + FoundryIQPolicyContextProvider + @tool"]
    Triage -->|handoff_to_audit_specialist| Aud["audit_specialist（财务报销合规审计专家）<br/>create_harness_agent (HarnessAgent + Foundry IQ)"]

    subgraph FIQ["Microsoft Foundry IQ 知识层 (Azure AI Search mode='agentic')"]
        KB["Knowledge Base: contoso-travel-policy-kb<br/>(gpt-5-mini 子查询规划 + EXTRACTIVE_DATA)"] --> KS["Knowledge Source: contoso-travel-policy-ks"]
        KS --> IDX["Search Index: contoso-travel-policy-idx<br/>(3072d text-embedding-3-large + L2 Semantic Reranker)"]
    end

    subgraph FMEM["Microsoft Foundry Memory 长期记忆层 (FoundryMemoryProvider)"]
        MS["Memory Store: contoso-travel-memory-store<br/>(scope='employee_zhangwei' · user_profile + chat_summary)"]
    end

    subgraph OTEL["OpenTelemetry + Azure Monitor Application Insights"]
        TR["AzureMonitorTraceExporter + ContosoSpanRecorder<br/>(invoke_agent · chat · execute_tool · foundry_iq.agentic_retrieve · foundry_memory.recall)"]
    end

    Dom -.->|before_run Agentic Retrieval| FIQ
    Ovs -.->|before_run Agentic Retrieval| FIQ
    Aud -.->|before_run Agentic Retrieval| FIQ

    Dom -.->|before_run / after_run Memory Recall| FMEM
    Ovs -.->|before_run / after_run Memory Recall| FMEM
    Aud -.->|before_run / after_run Memory Recall| FMEM

    Host -.->|Export OTel Traces & Spans| OTEL

    subgraph Harness["audit_specialist 内置 Harness 能力栈 + 多模态票据识别"]
        direction LR
        Vis["Content.from_data<br/>(多模态发票图片 OCR)"] --> Todo["TodoProvider<br/>(todos_add / todos_complete)"]
        Todo --> Eval["@tool 确定性审计<br/>(evaluate_reimbursement_claim)"]
        Eval --> Mem["FileMemoryProvider<br/>(file_memory_write -> audit_summary.md)"]
        Mem --> Compact["CompactionProvider<br/>(128K ContextWindowCompactionStrategy)"]
    end

    Aud --> Harness
```

---

## 源码特性与代码位置速查表

| 序号 | Agent Framework & Foundry 特性模块 | 关键 API / 类 | 实现文件与行号 |
| :--- | :--- | :--- | :--- |
| 1 | **OpenTelemetry + Application Insights 全链路追踪** | `configure_otel_providers`, `AzureMonitorTraceExporter`, `get_tracer()`, `ContosoSpanRecorder` | `main.py:124-243`, `showcase_cli.py:390-417` |
| 2 | **多模态发票/水单视觉识别审计 (Vision OCR)** | `build_multimodal_receipt_message`, `Content.from_data(media_type="image/png")` | `main.py:246-265`, `showcase_cli.py:372-379` |
| 3 | **Foundry 原生托管工具 (Code Interpreter 沙箱)** | `client.get_code_interpreter_tool()`, `create_code_interpreter_analyst_agent` | `main.py:1145-1192`, `showcase_cli.py:381-388` |
| 4 | **模型底座与无密钥认证** | `FoundryChatClient`, `DefaultAzureCredential` | `main.py:864-885` |
| 5 | **强类型函数工具与人机审批** | `@tool(approval_mode=...)`, `Annotated[..., Field(...)]` | `main.py:271-403`, `showcase_cli.py:67-77` |
| 6 | **Foundry IQ 智能体知识检索 (Agentic RAG)** | `FoundryIQPolicyContextProvider(AzureAISearchContextProvider)`, `mode="agentic"` | `main.py:428-588`, `setup_foundry_iq.py:1-290` |
| 7 | **Foundry Memory 跨会话长期记忆** | `ContosoFoundryMemoryProvider(FoundryMemoryProvider)`, `AIProjectClient.beta.memory_stores` | `main.py:591-815`, `setup_foundry_memory.py:1-145` |
| 8 | **双层拦截中间件 (流式兼容 + OTel Span)** | `@agent_middleware`, `@function_middleware`, `ResponseStream` | `main.py:818-861` |
| 9 | **Harness Agent 重装专家** | `create_harness_agent`, `AgentModeProvider(default_mode="execute")`, `FileSystemAgentFileStore` | `main.py:899-970` |
| 10 | **多智能体 Handoff 分诊编排** | `HandoffBuilder`, `.with_start_agent()`, `.add_handoff()` | `main.py:973-1102` |
| 11 | **Responses Protocol 托管适配** | `HandoffTriageAgent`, `ResponsesHostServer` | `main.py:1105-1205` |
| 12 | **会话状态序列化与跨进程恢复** | `agent.create_session()`, `session.to_dict()`, `AgentSession.from_dict()` | `showcase_cli.py:124-137` |
| 13 | **Pydantic 强类型结构化输出** | `BaseModel`, `options={"response_format": ReimbursementAuditReport}` | `showcase_cli.py:55-64`, `140-157` |
| 14 | **确定性有向图工作流** | `@executor`, `WorkflowBuilder`, `WorkflowContext` | `showcase_cli.py:84-103`, `205-217` |

## 快速运行与部署指南

### 1. 本地运行手册 6 大核心特性演示

```bash
cd src/agent-framework-agent-with-local-tools-responses
cp .env.example .env  # 替换 Foundry 项目、OpenAI 与 Azure AI Search 端点的占位值
uv sync --frozen
.venv/bin/python showcase_cli.py
```

### 2. 本地启动 Responses Protocol 容器服务并冒烟测试

```bash
# 终端 1：启动本地 8088 端口服务
azd ai agent run --no-client

# 终端 2：本地冒烟调用
azd ai agent invoke --local "我去上海出差 3 天，无特批情况下每日餐饮上限和住宿上限各是多少？"
```

### 3. 一键部署至 Microsoft Foundry 云端并远端调用

`azure.yaml` 声明模型部署，不绑定特定租户。请在目标 `azd` 环境中配置订阅、项目和 Search 端点；本地 `.env` 不随源码提交。首次创建差旅环境时，先预配基础设施，再初始化该环境的知识库与记忆库。

```bash
azd deploy --no-prompt
azd ai agent show --output json
azd ai agent invoke "我刚从东京（Tokyo）出差 5 天回来，请问海外高消费城市的酒店每晚上限和每日餐饮补贴上限各是多少美元？"
```

