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
4. **动态上下文提供器 (`TravelPolicyContextProvider`)**：继承 `ContextProvider`，在每次推理前（`before_run`）自动读取并注入 [`travel-policy.txt`](src/agent-framework-agent-with-local-tools-responses/travel-policy.txt)。
5. **双层中间件管道 (`@agent_middleware` + `@function_middleware`)**：
   - `compliance_guardrail_middleware`：兼容流式（`ResponseStream`）与非流式（`AgentResponse`），识别并短路拦截“拆分发票/假发票”等违规请求。
   - `tool_audit_middleware`：记录每次工具调用的参数与执行耗时。
6. **Foundry Hosted Agent 托管服务 (`ResponsesHostServer` + `HandoffTriageAgent`)**：在 [`main.py`](src/agent-framework-agent-with-local-tools-responses/main.py) 中将 Handoff 多智能体工作流封装为符合 OpenAI Responses Protocol `v2.0.0` 的服务端点。
7. **全特性本地演示 CLI ([`showcase_cli.py`](src/agent-framework-agent-with-local-tools-responses/showcase_cli.py))**：一键验证流式输出、`AgentSession` 多轮序列化恢复、Pydantic 结构化输出（`response_format`）、中间件合规拦截、Human-in-the-Loop 工具审批（`approval_mode="always_require"`）、`WorkflowBuilder` + `@executor` 确定性图工作流，以及 `HandoffBuilder` + `HarnessAgent` 多智能体分诊路由编排。

---

## 混合编排架构图（`HandoffBuilder` 分诊路由 + `HarnessAgent` 重装专家）

```mermaid
flowchart TB
    User["员工 / Responses API 请求"] --> Host["ResponsesHostServer + HandoffTriageAgent<br/>(main.py:483-539)"]
    Host --> Guard["@agent_middleware 合规护栏<br/>(compliance_guardrail_middleware)"]
    Guard --> Triage["triage_agent（差旅总台分诊专家）<br/>普通 Agent + require_per_service_call_history_persistence=True"]

    Triage -->|handoff_to_domestic_specialist| Dom["domestic_specialist（境内差旅专家）<br/>普通 Agent + TravelPolicyContextProvider + @tool"]
    Triage -->|handoff_to_overseas_specialist| Ovs["overseas_specialist（海外与机票专家）<br/>普通 Agent + TravelPolicyContextProvider + @tool"]
    Triage -->|handoff_to_audit_specialist| Aud["audit_specialist（财务报销合规审计专家）<br/>create_harness_agent (HarnessAgent)"]

    subgraph Harness["audit_specialist 内置 Harness 能力栈 (main.py:327-385)"]
        direction LR
        Todo["TodoProvider<br/>(todos_add / todos_complete)"] --> Eval["@tool 确定性审计<br/>(evaluate_reimbursement_claim)"]
        Eval --> Mem["FileMemoryProvider<br/>(file_memory_write -> audit_summary.md)"]
        Mem --> Compact["CompactionProvider<br/>(128K ContextWindowCompactionStrategy)"]
    end

    Aud --> Harness
```

---

## 源码特性与代码位置速查表

| 序号 | Agent Framework 特性模块 | 关键 API / 类 | 实现文件与行号 |
| :--- | :--- | :--- | :--- |
| 1 | **模型底座与无密钥认证** | `FoundryChatClient`, `AzureCliCredential`, `ManagedIdentityCredential` | `main.py:293-312` |
| 2 | **强类型函数工具与人机审批** | `@tool(approval_mode=...)`, `Annotated[..., Field(...)]` | `main.py:42-222`, `showcase_cli.py:67-77` |
| 3 | **动态上下文提供器 (RAG)** | `class TravelPolicyContextProvider(ContextProvider)` | `main.py:229-245` |
| 4 | **双层拦截中间件 (流式兼容)** | `@agent_middleware`, `@function_middleware`, `ResponseStream` | `main.py:252-290` |
| 5 | **Harness Agent 重装专家** | `create_harness_agent`, `AgentModeProvider(default_mode="execute")`, `FileSystemAgentFileStore` | `main.py:327-385` |
| 6 | **多智能体 Handoff 分诊编排** | `HandoffBuilder`, `.with_start_agent()`, `.add_handoff()` | `main.py:388-480` |
| 7 | **Responses Protocol 托管适配** | `HandoffTriageAgent(Agent)`, `from_agent_framework().run_async()` | `main.py:483-539` |
| 8 | **会话状态序列化与跨进程恢复** | `agent.create_session()`, `session.to_dict()`, `AgentSession.from_dict()` | `showcase_cli.py:124-137` |
| 9 | **Pydantic 强类型结构化输出** | `BaseModel`, `options={"response_format": TravelAuditReport}` | `showcase_cli.py:55-64`, `140-157` |
| 10 | **确定性有向图工作流** | `@executor`, `WorkflowBuilder`, `WorkflowContext` | `showcase_cli.py:84-103`, `205-217` |

## 快速运行与部署指南

### 1. 本地运行手册 6 大核心特性演示

```bash
cd src/agent-framework-agent-with-local-tools-responses
cp .env.example .env  # 填入 FOUNDRY_PROJECT_ENDPOINT 与 AZURE_AI_MODEL_DEPLOYMENT_NAME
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

```bash
azd deploy --no-prompt
azd ai agent show --output json
azd ai agent invoke "我刚从东京（Tokyo）出差 5 天回来，请问海外高消费城市的酒店每晚上限和每日餐饮补贴上限各是多少美元？"
```

