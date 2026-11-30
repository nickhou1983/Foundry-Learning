# Contoso Travel Policy & Expense Concierge (`travel-concierge-af`)

基于 [《Microsoft Agent Framework 快速入门与功能详细配置手册》](../microsoft-agent-framework-manual.zh-CN.md) 实现的首个 **Microsoft Agent Framework** 实战项目，托管运行在 **Microsoft Foundry Agent Service (Responses Protocol v2.0.0)**。

## 核心架构与特性覆盖

本项目在 [`src/agent-framework-agent-with-local-tools-responses/`](src/agent-framework-agent-with-local-tools-responses/) 中完整实现了手册的核心功能模块：

1. **`FoundryChatClient` + `DefaultAzureCredential`**：无密钥 RBAC 身份认证直连 Microsoft Foundry 项目与 `gpt-5-mini` 部署。
2. **Function Tools (`@tool`)**：
   - `calculate_travel_allowance`：测算境内一线/常规城市（RMB）及海外高消费/标准城市（USD）的每日餐饮补贴上限、住宿上限与总预算。
   - `evaluate_reimbursement_claim`：审核差旅报销单的餐饮/住宿超标情况、30 个自然日报销提交时效及三级审批人矩阵（Direct Manager / Department Director / VP）。
3. **动态上下文提供器 (`TravelPolicyContextProvider`)**：继承 `ContextProvider`，在每次推理前（`before_run`）自动读取并注入 [`travel-policy.txt`](src/agent-framework-agent-with-local-tools-responses/travel-policy.txt)。
4. **双层中间件管道 (`@agent_middleware` + `@function_middleware`)**：
   - `compliance_guardrail_middleware`：识别并短路拦截“拆分发票/假发票”等违规请求。
   - `tool_audit_middleware`：记录每次工具调用的参数与执行耗时。
5. **Foundry Hosted Agent 托管服务 (`ResponsesHostServer`)**：在 [`main.py`](src/agent-framework-agent-with-local-tools-responses/main.py) 中暴露符合 OpenAI Responses Protocol `v2.0.0` 的服务端点。
6. **全特性本地演示 CLI ([`showcase_cli.py`](src/agent-framework-agent-with-local-tools-responses/showcase_cli.py))**：一键验证流式输出、`AgentSession` 多轮序列化恢复、Pydantic 结构化输出（`response_format`）、中间件合规拦截、Human-in-the-Loop 工具审批（`approval_mode="always_require"`）及 `WorkflowBuilder` + `@executor` 确定性图工作流。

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

