# Microsoft Agent Framework：架构详解、快速入门与全功能详细配置手册

> **适用版本与基准**：基于 Microsoft Agent Framework 最新官方规范（Python SDK `agent-framework` `1.26.0`、.NET SDK `Microsoft.Agents.AI`、Go SDK `github.com/microsoft/agent-framework-go` Public Preview）整理。
> **与本目录手册的关系**：
> - 若想了解 **Microsoft Foundry 云端 Agent 平台全景**（Prompt Agent / Hosted Agent / Voice Agent），请参考 [`microsoft-foundry-agent-manual.zh-CN.md`](./microsoft-foundry-agent-manual.zh-CN.md) 与 [`microsoft-foundry-agent-quickstart.zh-CN.md`](./microsoft-foundry-agent-quickstart.zh-CN.md)。
> - 若想了解 **云端零代码托管的 Copilot Harness**（`harness.type: microsoft_copilot_preview`），请参考 [`microsoft-foundry-copilot-harness-manual.zh-CN.md`](./microsoft-foundry-copilot-harness-manual.zh-CN.md)。
> - 若想了解 **知识库检索增强（Foundry IQ）** 或 **企业办公生态接入（Agent 365）**，请参考 [`microsoft-foundry-iq-manual.zh-CN.md`](./microsoft-foundry-iq-manual.zh-CN.md) 与 [`microsoft-agent-365-manual.zh-CN.md`](./microsoft-agent-365-manual.zh-CN.md)。

---

## 目录导航

1. [什么是 Microsoft Agent Framework？（定位与演进全景）](#1-什么是-microsoft-agent-framework定位与演进全景)
2. [15 分钟快速入门（Step-by-Step 实战演练）](#2-15-分钟快速入门step-by-step-实战演练)
3. [核心配置详解（一）：Agent 客户端、运行参数与结构化输出](#3-核心配置详解一agent-客户端运行参数与结构化输出)
4. [核心配置详解（二）：工具系统（Tools）、人工审批（HITL）与 MCP 集成](#4-核心配置详解二工具系统tools人工审批hitl与-mcp-集成)
5. [核心配置详解（三）：会话（Sessions）、记忆（Memory）与上下文压缩（Compaction）](#5-核心配置详解三会话sessions记忆memory与上下文压缩compaction)
6. [核心配置详解（四）：中间件管道（Middleware Pipeline）与 FIDES 安全护栏](#6-核心配置详解四中间件管道middleware-pipeline与-fides-安全护栏)
7. [核心配置详解（五）：Agent Harness（开箱即用的长程自主任务脚手架）](#7-核心配置详解五agent-harness开箱即用的长程自主任务脚手架)
8. [核心配置详解（六）：工作流引擎（Workflows）与五大编排模式（Orchestrations）](#8-核心配置详解六工作流引擎workflows与五大编排模式orchestrations)
9. [核心配置详解（七）：声明式 YAML、可观测性（OpenTelemetry）与生产托管部署（Hosting）](#9-核心配置详解七声明式-yaml可观测性opentelemetry与生产托管部署hosting)
10. [本仓库 `travel-policy.txt` 端到端实战模板与生产排查清单](#10-本仓库-travel-policytxt-端到端实战模板与生产排查清单)

---

## 1. 什么是 Microsoft Agent Framework？（定位与演进全景）

### 1.1 核心定义

**Microsoft Agent Framework**（开源仓库：[`microsoft/agent-framework`](https://github.com/microsoft/agent-framework) 与 [`microsoft/agent-framework-go`](https://github.com/microsoft/agent-framework-go)）是微软官方推出的**新一代开源、跨语言（Python、.NET/C#、Go）AI 智能体与多智能体工作流开发框架**。

它是 **Semantic Kernel（语义内核）** 与 **AutoGen** 的**官方直接继任者（Direct Successor）**，由原 Semantic Kernel 与 AutoGen 团队联合打造：
- 吸收了 **AutoGen** 极简的单智能体/多智能体编排抽象（如 Sequential、Concurrent、Handoff、Group Chat、Magentic-One）；
- 融合了 **Semantic Kernel** 的企业级工程底座（会话状态管理 `AgentSession`、强类型安全、三层中间件管道 `Middleware`、OpenTelemetry 全链路遥测、丰富的模型与向量库连接器）；
- 全新引入了**确定性工作流引擎（Workflows：函数式 `@workflow` + 图计算 `WorkflowBuilder` Pregel 超步模型）**以及**内置长程自主运行脚手架（Agent Harness）**。

---

### 1.2 为什么需要 Microsoft Agent Framework？（与 AutoGen / Semantic Kernel 对比）

| 维度 | AutoGen | Semantic Kernel | Microsoft Agent Framework（统一继任者） |
| :--- | :--- | :--- | :--- |
| **定位阶段** | 多智能体研究与实验先锋 | 企业级 AI 插件与编排 SDK | **生产级统一智能体与工作流标准框架** |
| **多智能体编排** | 强（GroupChat、Swarm、Magentic-One），但较难固定确定性业务路径 | 提供了实验性 Agent 抽象，但多智能体图编排较重 | **同时支持 5 大动态多智能体编排 + 确定性图工作流（Pregel BSP）+ 原生 Python 函数式工作流** |
| **长程任务脚手架（Harness）** | 需自行拼装循环与文件/技能工具 | 需手工组装插件与 Planner | **原生内置 `HarnessAgent`（Plan/Execute 双模式、Todo 追踪、上下文压缩、文件内存、Skills、后台子 Agent）** |
| **状态与记忆管理** | 偏重内存消息传递 | ChatHistory + Memory Store | **统一 `AgentSession` + 可插拔 `HistoryProvider` / `ContextProvider` + 原子消息组压缩 `Compaction`** |
| **拦截器与安全治理** | 有限的 Hook 机制 | Filter 管道 | **三层 Middleware（Agent / Function / Chat）+ HITL 审批流 + FIDES 信息流控制（IFC）** |
| **语言与底层标准** | Python 为主（.NET 覆盖有限） | C#、Python、Java | **Python（`>=3.11`）、.NET（基于 `Microsoft.Extensions.AI`）、Go（`1.26+`）三端对齐** |
| **云端托管与协议互联** | 需自行封装 FastAPI/容器 | 需自行封装 ASP.NET / FastAPI | **原生支持 Foundry Hosted Agent（Responses / Invocations_ws）、A2A、MCP Server/Client、AG-UI、ChatKit、DevUI** |

> 💡 **迁移建议**：官方已提供 [Semantic Kernel 迁移指南](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-semantic-kernel/) 与 [AutoGen 迁移指南](https://learn.microsoft.com/en-us/agent-framework/migration-guide/from-autogen/)。所有新启动的智能体与多智能体项目均应直接基于 **Microsoft Agent Framework** 构建。

---

### 1.3 架构全景图（四大支柱与运行层次）

```mermaid
flowchart TB
    subgraph L4["4. 托管、协议暴露与开发者界面 (Hosting, Protocols & UI)"]
        FoundryHost["Foundry Hosted Agent<br/>(ResponsesHostServer / InvocationsHostServer)"]
        AspNet["ASP.NET Core / FastAPI / Azure Functions<br/>(Microsoft.Agents.AI.Hosting / Durable)"]
        Protocols["互联协议：MCP Server · A2A · AG-UI · ChatKit · DevUI"]
    end

    subgraph L3["3. 编排与长程执行层 (Workflows, Orchestrations & Harness)"]
        FuncWF["函数式工作流 (Python)<br/>@workflow + @step + RunContext"]
        GraphWF["图工作流 (Python / C# / Go)<br/>WorkflowBuilder + Pregel 超步 + Checkpoint"]
        Orch["5 大多智能体编排<br/>Sequential · Concurrent · Handoff · GroupChat · Magentic"]
        Harness["Agent Harness (长程自主运行时)<br/>Plan/Execute · Todo · Compaction · FileMemory · Skills · Subagents"]
    end

    subgraph L2["2. 智能体核心运行时与横切治理 (Agent Runtime & Governance)"]
        AgentCore["Agent / AIAgent<br/>(run / stream / Structured Outputs / Declarative YAML)"]
        SessionMem["会话与记忆 (AgentSession)<br/>HistoryProvider · ContextProvider · Compaction"]
        ToolsMCP["工具与 MCP 生态<br/>@tool / AIFunction · HITL 审批 · MCPStdio / StreamableHTTP / Hosted MCP"]
        MiddlewareOtel["三层中间件与安全遥测<br/>Agent / Function / Chat Middleware · OpenTelemetry · FIDES"]
    end

    subgraph L1["1. 模型客户端与底座连接层 (Model Clients & Backing Stores)"]
        Clients["FoundryChatClient · OpenAIChatClient · AnthropicClient<br/>BedrockChatClient · OllamaChatClient · Copilot / Claude / A2A Proxy"]
        Stores["Foundry Memory · Foundry IQ (AI Search) · Redis · Cosmos DB · Mem0 · Neo4j"]
    end

    L4 --> L3
    L3 --> L2
    L2 --> L1
```

---

### 1.4 与 Microsoft Foundry 生态组件的选型边界

在 Microsoft Foundry 体系中，经常容易混淆 **Agent Framework SDK**、**Foundry Hosted Agent** 与 **Foundry Copilot Harness**。下表明确区分三者：

| 方案名称 | 代码控制权 | 运行时位置 | 适用场景 |
| :--- | :--- | :--- | :--- |
| **Foundry Prompt Agent** | 零代码 / 声明式配置 | Foundry 云端托管运行时 | 快速构建单智能体问答、挂载 Foundry IQ 知识库与标准 MCP 工具 |
| **Foundry Managed Copilot Harness** (`microsoft_copilot_preview`) | 仅编写指令与工具声明（`azure.yaml`） | Foundry 云端托管的 Copilot 引擎 | 不想维护 Python/C# 代码，但需要云端直接提供多步规划与子智能体分解能力 |
| **Microsoft Agent Framework（自托管）** | **100% 代码完全掌控**（含 SDK 内置 `HarnessAgent`） | 任意环境（本地、AKS、ACA、App Service、函数计算） | 需要自定义中间件、复杂图工作流、多模型混用（OpenAI + Anthropic + Ollama）或私有化部署 |
| **Microsoft Agent Framework + Foundry Hosted Agent** | **100% 代码完全掌控** + **`ResponsesHostServer` 封装** | **托管在 Microsoft Foundry 容器运行时中**（通过 `azd ai agent` 部署） | **企业级黄金组合**：既享受 Agent Framework 完整的自定义代码/工作流能力，又无缝接入 Foundry 的 RBAC、评测优化（Observe/Eval）、Application Insights 追踪与 Playground |

---

### 1.5 多语言 SDK 与模块化包矩阵

#### （1）Python 包矩阵（要求 Python `>= 3.11`）

Microsoft Agent Framework 在 Python 端采用**核心包 + 按需集成扩展包**的架构：

| 包名称 | 安装方式与用途说明 |
| :--- | :--- |
| `agent-framework` | **全量聚合包**：`pip install agent-framework` 默认安装 `agent-framework-core` 及所有官方集成连接器，开箱即用 |
| `agent-framework-core` | **最小核心包**：仅含 `Agent`、`WorkflowBuilder`、`@workflow`、`Harness`、基础 `OpenAIChatClient`、会话与中间件，不含额外云厂商依赖。可配合 Extras 按需安装，如 `pip install "agent-framework-core[foundry,anthropic]"` |
| `agent-framework-foundry` | Microsoft Foundry 专属客户端（`FoundryChatClient`、`FoundryAgent`、`FoundryMemoryProvider`、`FoundryEmbeddingClient`） |
| `agent-framework-foundry-hosting` | 将 Agent 或 Workflow 包装为 Foundry Hosted Agent 容器服务（`ResponsesHostServer`、`InvocationsHostServer`） |
| `agent-framework-anthropic` / `bedrock` / `ollama` / `google` / `mistralai` | 各主流大模型提供商原生客户端适配器 |
| `agent-framework-declarative` | YAML 声明式智能体加载器（`AgentFactory`） |
| `agent-framework-tools` | Harness 扩展工具包（如本地 `ShellTool` 等） |
| `agent-framework-fides` | 基于信息流控制（IFC）的 `SecureAgentConfig` 安全防护扩展 |
| `agent-framework-devui` | 开发者本地可视化调试 Web UI 与 OpenAI 兼容网关（`devui` CLI） |
| `agent-framework-ag-ui` / `chatkit` / `a2a` / `durable` | 前端流式交互协议（AG-UI / ChatKit）、Agent2Agent 协议及 Azure Durable Functions 集成 |
| `agent-framework-redis` / `cosmos` / `mem0` / `neo4j` / `azure-ai-search` | 持久化历史、语义记忆与企业知识检索 Context Provider 扩展 |

#### （2）.NET / C# NuGet 包矩阵（基于 `Microsoft.Extensions.AI`）

| NuGet 包名称 | 用途说明 |
| :--- | :--- |
| `Microsoft.Agents.AI` | 核心包：`AIAgent`、`ChatClientAgent`、`AgentSession`、`AIContextProvider`、Compaction、Middleware |
| `Microsoft.Agents.AI.OpenAI` | OpenAI / Azure OpenAI `IChatClient` 快速转换为 `AIAgent` 的扩展方法 |
| `Microsoft.Agents.AI.Foundry` | Microsoft Foundry 集成：`AIProjectClient.AsAIAgent(...)`、`FoundryAgent`、`FoundryMemoryProvider` |
| `Microsoft.Agents.AI.Foundry.Hosting` | Foundry Hosted Agent 托管（`AgentHost.CreateBuilder`、`AddFoundryResponses`、`MapFoundryResponses`） |
| `Microsoft.Agents.AI.Harness` | .NET 版 `HarnessAgent`（`chatClient.AsHarnessAgent(...)`、`HarnessAgentOptions`） |
| `Microsoft.Agents.AI.Workflows` | 图工作流与 5 大编排模式（`WorkflowBuilder`、`AgentWorkflowBuilder`、`InProcessExecution`） |
| `Microsoft.Agents.AI.Declarative` | YAML 声明式智能体工厂（`ChatClientPromptAgentFactory`） |
| `Microsoft.Agents.AI.Hosting` / `Hosting.A2A.AspNetCore` / `Hosting.AGUI.AspNetCore` | ASP.NET Core 依赖注入（`builder.AddAIAgent`、`builder.AddWorkflow`）与协议端点映射 |
| `Microsoft.Agents.AI.DevUI` / `Aspire.Hosting.AgentFramework.DevUI` | .NET 单服务与 .NET Aspire 多智能体聚合调试 UI |

#### （3）Go 模块（要求 Go `1.26+`，当前处于 Public Preview）

```bash
go get github.com/microsoft/agent-framework-go@latest
```
核心子包包括：`agent`、`agent/harness`、`agent/compaction`、`workflows`、`providers/foundry`、`providers/openai`、`providers/anthropic`、`providers/bedrock`、`contextproviders/redis`、`mcp`、`hosting/a2a` 等。

---

## 2. 15 分钟快速入门（Step-by-Step 实战演练）

本节带你从零开始，通过 7 个递进步骤掌握 Microsoft Agent Framework 的核心用法。

### 2.1 环境准备、安装与安全认证配置

> 🔒 **安全准则**：绝不在代码或脚本中硬编码任何 API Key。在连接 Microsoft Foundry 或 Azure OpenAI 时，优先使用基于微软 Entra ID 的无密钥认证（本地开发使用 `AzureCliCredential`，生产环境使用 `ManagedIdentityCredential`）。
> ⚠️ **Python `.env` 重要提示**：**Agent Framework 不会自动读取 `.env` 文件**。如果在本地使用 `.env` 管理环境变量，必须在入口代码显式调用 `from dotenv import load_dotenv; load_dotenv()`。

#### 安装命令

```bash
# ===== Python (需 Python >= 3.11) =====
# 方式 A：安装完整版（推荐快速入门）
pip install agent-framework python-dotenv

# 方式 B：最小化按需安装（推荐生产镜像）
pip install "agent-framework-core[foundry]" python-dotenv

# ===== .NET / C# =====
dotnet add package Microsoft.Agents.AI.Foundry --prerelease
dotnet add package Azure.AI.Projects --prerelease
dotnet add package Azure.Identity

# ===== Go (需 Go >= 1.26) =====
go get github.com/microsoft/agent-framework-go@latest
```

#### 配置环境变量与登录 Azure CLI

```bash
az login
export FOUNDRY_PROJECT_ENDPOINT="https://<your-foundry-resource>.services.ai.azure.com/api/projects/<your-project>"
export FOUNDRY_MODEL="gpt-5.4-mini"   # 或 gpt-4o / gpt-4.1 等已部署模型名
```

---

### 2.2 Step 1：创建并运行第一个 Agent（同步与流式）

#### Python 示例

```python
import asyncio
import os
from dotenv import load_dotenv
from azure.identity import AzureCliCredential
from agent_framework import Agent
from agent_framework.foundry import FoundryChatClient

load_dotenv()  # 显式加载 .env

async def main() -> None:
    # 1. 初始化 Foundry 聊天客户端
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ["FOUNDRY_MODEL"],
        credential=AzureCliCredential(),
    )

    # 2. 创建 Agent（也可使用 client.as_agent(...) 简写）
    agent = Agent(
        client=client,
        name="TravelPolicyBot",
        instructions="你是 Contoso 差旅合规助手，回答简洁准确。",
    )

    # 3. 非流式调用：返回完整的 AgentResponse
    response = await agent.run("赴西雅图出差的酒店每晚报销上限是多少？")
    print(f"[非流式结果]\n{response.text}\n")

    # 4. 流式调用：返回 ResponseStream，边生成边消费，最后获取汇总结果
    print("[流式输出] ", end="", flush=True)
    stream = agent.run("请用三点总结报销审批的基本要求。", stream=True)
    async for update in stream:
        if update.text:
            print(update.text, end="", flush=True)
    print()

    final_response = await stream.get_final_response()
    print(f"[流式汇总消息数]: {len(final_response.messages)}")

if __name__ == "__main__":
    asyncio.run(main())
```

#### C# / .NET 示例

```csharp
using System;
using Azure.AI.Projects;
using Azure.Identity;
using Microsoft.Agents.AI;

string endpoint = Environment.GetEnvironmentVariable("FOUNDRY_PROJECT_ENDPOINT")
    ?? throw new InvalidOperationException("FOUNDRY_PROJECT_ENDPOINT is not set.");
string model = Environment.GetEnvironmentVariable("FOUNDRY_MODEL") ?? "gpt-5.4-mini";

// 1. 通过 AIProjectClient 直接构建本地 AIAgent
AIProjectClient projectClient = new(new Uri(endpoint), new AzureCliCredential());
AIAgent agent = projectClient.AsAIAgent(
    model: model,
    instructions: "你是 Contoso 差旅合规助手，回答简洁准确。",
    name: "TravelPolicyBot");

// 2. 非流式运行
AgentResponse response = await agent.RunAsync("赴西雅图出差的酒店每晚报销上限是多少？");
Console.WriteLine(response.Text);

// 3. 流式运行
await foreach (AgentResponseUpdate update in agent.RunStreamingAsync("请用三点总结报销审批的基本要求。"))
{
    Console.Write(update.Text);
}
Console.WriteLine();
```

#### Go 示例

```go
package main

import (
	"context"
	"fmt"
	"os"

	"github.com/Azure/azure-sdk-for-go/sdk/azidentity"
	"github.com/microsoft/agent-framework-go/agent"
	"github.com/microsoft/agent-framework-go/providers/foundry"
)

func main() {
	ctx := context.Background()
	cred, err := azidentity.NewAzureCLICredential(nil)
	if err != nil {
		panic(err)
	}

	a, err := foundry.NewAgent(
		os.Getenv("FOUNDRY_PROJECT_ENDPOINT"),
		cred,
		foundry.ModelDeployment(os.Getenv("FOUNDRY_MODEL")),
		foundry.AgentConfig{
			Config: agent.Config{
				Name:         "TravelPolicyBot",
				Instructions: "你是 Contoso 差旅合规助手，回答简洁准确。",
			},
		},
	)
	if err != nil {
		panic(err)
	}

	resp, err := a.Run(ctx, "赴西雅图出差的酒店每晚报销上限是多少？")
	if err != nil {
		panic(err)
	}
	fmt.Println(resp.Text())
}
```

---

### 2.3 Step 2：挂载自定义函数工具（Function Tools）

使用 `@tool` 装饰器（Python）或 `AIFunctionFactory.Create`（C#）将本地业务函数暴露给模型，框架会自动生成 JSON Schema 并执行工具调用循环。

#### Python 示例

```python
from typing import Annotated
from pydantic import Field
from agent_framework import Agent, FunctionInvocationContext, tool

@tool(approval_mode="never_require")
def check_hotel_limit(
    city: Annotated[str, Field(description="出差目的地城市名称，如 Seattle, New York")],
    nightly_rate: Annotated[float, Field(description="酒店每晚不含税房费（美元）")],
    ctx: FunctionInvocationContext,  # 框架自动注入运行时上下文，不暴露给模型 Schema
) -> str:
    """检查员工预订的酒店每晚价格是否符合公司差旅报销标准。"""
    high_cost_cities = {"new york", "san francisco", "tokyo", "london", "zurich"}
    limit = 350.0 if city.lower() in high_cost_cities else 250.0
    user_id = ctx.kwargs.get("user_id", "anonymous")
    if nightly_rate <= limit:
        return f"[用户 {user_id}] {city} 酒店房费 ${nightly_rate}/晚 符合标准（上限 ${limit}/晚），无需额外审批。"
    return f"[用户 {user_id}] {city} 酒店房费 ${nightly_rate}/晚 超出标准（上限 ${limit}/晚），需 VP 审批。"

# 挂载工具并在运行时透传 function_invocation_kwargs
agent = Agent(
    client=client,
    name="ExpenseChecker",
    instructions="你是差旅合规审核员，请调用工具核实酒店价格是否合规。",
    tools=[check_hotel_limit],
)

response = await agent.run(
    "我去西雅图出差，订了每晚 280 美元的酒店，合规吗？",
    function_invocation_kwargs={"user_id": "emp-10086"},
)
print(response.text)
```

#### C# / .NET 示例

```csharp
using System.ComponentModel;
using Microsoft.Extensions.AI;

[Description("检查员工预订的酒店每晚价格是否符合公司差旅报销标准。")]
static string CheckHotelLimit(
    [Description("出差目的地城市名称")] string city,
    [Description("酒店每晚不含税房费（美元）")] double nightlyRate)
{
    bool isHighCost = city.Equals("New York", StringComparison.OrdinalIgnoreCase)
                   || city.Equals("San Francisco", StringComparison.OrdinalIgnoreCase);
    double limit = isHighCost ? 350.0 : 250.0;
    return nightlyRate <= limit
        ? $"{city} 酒店 ${nightlyRate}/晚 符合标准（上限 ${limit}）。"
        : $"{city} 酒店 ${nightlyRate}/晚 超出上限 ${limit}，需 VP 审批。";
}

AIAgent agent = projectClient.AsAIAgent(
    model: model,
    instructions: "你是差旅合规审核员，请调用工具核实酒店价格是否合规。",
    name: "ExpenseChecker",
    tools: [AIFunctionFactory.Create(CheckHotelLimit)]);
```

---

### 2.4 Step 3：多轮对话与持久化会话（`AgentSession`）

`Agent.run()` 默认是**无状态（Stateless）**的。要维持多轮对话上下文，只需创建并传入 `AgentSession`：

```python
# 1. 创建新会话
session = agent.create_session()

# 2. 第一轮对话
await agent.run("我下周要去纽约出差 3 天，预订了每晚 320 美元的酒店。", session=session)

# 3. 第二轮对话（自动携带上一轮上下文）
resp = await agent.run("如果我改去西雅图，同样的酒店价格还需要 VP 审批吗？", session=session)
print(resp.text)

# 4. 将会话序列化保存到数据库/文件，并在后续请求中恢复
serialized_dict = session.to_dict()
restored_session = AgentSession.from_dict(serialized_dict)
```

---

### 2.5 Step 4：挂载长期记忆与自定义上下文提供程序（`ContextProvider`）

通过 `ContextProvider`（Python）或 `AIContextProvider`（C#），可以在每次模型调用前注入动态记忆/指令（`before_run` / `ProvideAIContextAsync`），并在调用后提取信息持久化（`after_run` / `StoreAIContextAsync`）。

```python
from typing import Any
from agent_framework import Agent, AgentSession, ContextProvider, Message, SessionContext

class EmployeeProfileProvider(ContextProvider):
    """在每次运行前向模型注入员工职级与部门信息，并在运行后记录审计状态。"""

    def __init__(self) -> None:
        super().__init__(source_id="employee_profile")

    async def before_run(
        self,
        *,
        agent: Any,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        emp_level = state.get("employee_level", "L61-Senior Engineer")
        context.extend_instructions(
            self.source_id,
            f"当前咨询员工职级为：{emp_level}。差旅审批遵循 Contoso 差旅政策。",
        )

    async def after_run(
        self,
        *,
        agent: Any,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        state["query_count"] = state.get("query_count", 0) + 1

agent = Agent(
    client=client,
    instructions="你是差旅顾问。",
    context_providers=[EmployeeProfileProvider()],
)
```

---

### 2.6 Step 5：启用敏感操作人工审批（Human-in-the-Loop Tool Approvals）

对于退款、付款、提交报销单或修改生产配置等高危工具，只需设置 `approval_mode="always_require"`（Python）或包裹 `ApprovalRequiredAIFunction`（C#），框架会在调用工具前自动暂停并返回审批请求：

```python
from agent_framework import Agent, Message, tool

@tool(approval_mode="always_require")
def submit_reimbursement(amount: float, reason: str) -> str:
    """正式向财务系统提交差旅报销单（高危操作，需人工审批）。"""
    return f"报销单（金额 ${amount:.2f}，事由：{reason}）已成功提交至财务系统！"

async def run_with_hitl(agent: Agent) -> None:
    session = agent.create_session()
    result = await agent.run("请帮我提交一笔 680 美元的西雅图差旅报销单。", session=session)

    # 循环处理所有待审批的工具调用请求
    while result.user_input_requests:
        approval_messages: list[Message] = []
        for req in result.user_input_requests:
            print(f"⚠️ 审批拦截 -> 工具名: {req.function_call.name}, 参数: {req.function_call.arguments}")
            # 生产中替换为前端审批弹窗或 IM 卡片回调
            approved = True
            approval_messages.append(
                Message(role="user", contents=[req.to_function_approval_response(approved)])
            )
        # 必须携带同一个 session 将审批决定发回 Agent 继续执行
        result = await agent.run(approval_messages, session=session)

    print(f"最终回复：{result.text}")
```

---

### 2.7 Step 6：一键开启 OpenTelemetry 全链路可观测性

Agent Framework 原生遵循 OpenTelemetry GenAI 语义规范，一行代码即可在控制台或 Azure Monitor（Application Insights）输出 Agent、Workflow 与 Tool 调用的 Trace、Metric 与日志：

```python
from agent_framework.observability import configure_otel_providers, enable_instrumentation

# 本地开发：直接向终端打印 Trace/Span（设置 OTEL_EXPORTER_OTLP_ENDPOINT 可导出至 Jaeger/Aspire Dashboard）
configure_otel_providers(
    service_name="contoso-travel-agent",
    enable_sensitive_data=True,  # 仅在本地开发环境开启 Prompt/Tool 参数明文记录
)
enable_instrumentation(enable_sensitive_data=True)
```

---

### 2.8 Step 7：一行代码升级为 Harness Agent 或启动 DevUI 可视化调试

```python
# 方式 A：升级为具备 Todo、Plan/Execute、上下文压缩和文件内存的 Harness Agent
from agent_framework.harness import create_harness_agent

harness_agent = create_harness_agent(
    client,
    name="TravelResearchHarness",
    instructions="帮助用户规划跨国差旅并核对各项政策预算。",
    tools=[check_hotel_limit],
    skills_paths=["./skills"],
)

# 方式 B：使用 DevUI 在浏览器 (http://localhost:8080) 交互式调试并查看 OpenTelemetry 火焰图
from agent_framework.devui import serve
serve(entities=[agent, harness_agent], auto_open=True)
```

---

## 3. 核心配置详解（一）：Agent 客户端、运行参数与结构化输出

### 3.1 `Agent` / `AIAgent` 两大实现形态

在 Agent Framework 中，所有智能体统一暴露 `SupportsAgentRun`（Python）或 `AIAgent`（C#）接口，底层分为两大类：

| 类别 | 核心类名 | 会话与工具执行机制 | 典型适用场景 |
| :--- | :--- | :--- | :--- |
| **应用侧 ChatClient 智能体** | Python: `Agent(client=...)` / `RawAgent`<br/>C#: `ChatClientAgent` / `chatClient.AsAIAgent(...)` | 由你的应用进程驱动工具调用循环、Middleware 管道、ContextProvider 与 Compaction | **最常用模式**：灵活对接任意模型，完全控制本地工具、记忆和工作流 |
| **远端托管代理智能体（Remote Agent Proxies）** | `FoundryAgent`（云端已注册 Agent）<br/>`A2AAgent`（远端 A2A 协议智能体）<br/>`GitHubCopilotAgent` / `ClaudeAgent` | 远端服务维护运行时或执行环境，本地 SDK 作为标准类型安全的代理客户端，可无缝编入本地 `WorkflowBuilder` | 跨团队复用 Foundry 云端已发布的命名 Agent（通过 `agent_name` + `agent_version` 绑定）或混合编排外部 A2A 智能体 |

---

### 3.2 模型客户端（Chat Clients）全配置矩阵

| 模型服务商 | Python 客户端类与包 | .NET 接入方式 | 关键初始化参数 |
| :--- | :--- | :--- | :--- |
| **Microsoft Foundry (推荐)** | `FoundryChatClient`<br/>(`agent_framework.foundry`) | `AIProjectClient` -> `.GetProjectOpenAIClient().GetProjectResponsesClient().AsIChatClient(model)` | `project_endpoint`, `model`, `credential` (`AzureCliCredential` / `ManagedIdentityCredential`) |
| **OpenAI / Azure OpenAI (Responses API)** | `OpenAIChatClient`<br/>(`agent_framework.openai`) | `OpenAIClient.GetResponsesClient(model).AsAIAgent(...)` | `model`, `api_key` 或 `azure_endpoint` + `credential` |
| **OpenAI / 兼容网关 (Chat Completions API)** | `OpenAIChatCompletionClient`<br/>(`agent_framework.openai`) | `OpenAIClient.GetChatClient(model).AsAIAgent(...)` | `model`, `base_url`（支持 vLLM、LiteLLM、GitHub Models 等兼容端点） |
| **Anthropic Claude** | `AnthropicClient`<br/>(`agent_framework.anthropic`) | 通过 `Microsoft.Extensions.AI` 适配器接入 | `model`（如 `claude-sonnet-4-5`）, `api_key` |
| **AWS Bedrock** | `BedrockChatClient`<br/>(`agent_framework.bedrock`) | AWS Bedrock `IChatClient` | `model_id`, `region_name` |
| **Ollama (本地私有模型)** | `OllamaChatClient`<br/>(`agent_framework.ollama`) | `OllamaChatClient` (`Microsoft.Extensions.AI.Ollama`) | `host`（默认 `http://localhost:11434`）, `model` |

---

### 3.3 运行级选项（`default_options` 与 `options` TypedDict 详解）

在 Python SDK 中，模型采样与推理参数通过强类型 `TypedDict`（如 `FoundryChatOptions`、`OpenAIChatOptions`、`AnthropicChatOptions`）传入：
- **构造时默认参数**：传入 `Agent(..., default_options={...})`；
- **单次运行覆盖参数**：传入 `await agent.run(..., options={...})`（运行级字典会与 `default_options` 合并，同名键以 `options` 为准）。

> ⚠️ **常见误区提醒**：`tools` 与 `instructions` 是 `Agent(...)` 和 `agent.run(...)` 的**顶层关键字参数**，不要把它们塞进 `options` 字典中。

| `options` / `ChatOptions` 键名 | 类型 | 默认值/适用范围 | 详细说明 |
| :--- | :--- | :--- | :--- |
| `temperature` | `float` | 模型默认（通常 `1.0`） | 采样温度（`0.0` ~ `2.0`）。注意：对 `o3` / `gpt-5` 推理模式可能不支持或被忽略 |
| `top_p` | `float` | `1.0` | 核采样阈值 |
| `max_tokens` | `int` | 模型默认 | 单次模型响应允许生成的最大 Token 数 |
| `reasoning` | `dict` | `None` | 推理模型专属配置，如 `{"effort": "low" \| "medium" \| "high", "summary": "auto" \| "concise" \| "detailed"}` |
| `tool_choice` | `str \| dict` | `"auto"` | 工具选择策略：`"auto"`、`"none"`、`"required"` 或指定特定工具 `{"type": "function", "name": "..."}` |
| `allow_multiple_tool_calls` | `bool` | `True` | 是否允许模型在单个 Turn 中生成多个并行工具调用 |
| `response_format` | `type[BaseModel] \| dict` | `None` | 结构化输出 Schema（可直接传入 Pydantic `BaseModel` 子类或 JSON Schema 字典） |
| `store` | `bool` | `True` (Responses API) | 是否在服务端存储 Responses 会话记录；若使用本地 `InMemoryHistoryProvider` 或 Compaction，建议了解其与服务端状态的配合 |
| ` conversation_id` | `str` | `None` | 显式指定远端会话 ID（通常由 `AgentSession.service_session_id` 自动管理） |
| `metadata` | `dict[str, str]` | `None` | 附加在模型请求上的键值对元数据（用于审计、账单归因或评测过滤） |
| `extra_body` / `additional_chat_options` | `dict[str, Any]` | `None` | 透传底层模型提供商特有的扩展字段 |

---

### 3.4 流式响应门控与高级流控制（`ResponseStream`）

在 Python 中，`agent.run(..., stream=True)` 返回 `ResponseStream` 对象。它不仅是一个异步迭代器（`async for update in stream:`），还内置了强大的流式转换与门控 API：

| 方法名称 | 用途说明 | 典型场景 |
| :--- | :--- | :--- |
| `await stream.get_final_response()` | 消费完流（或直接调用自动耗尽流）并聚合为完整的 `AgentResponse` | 既要实时向前端推送流式增量，又要在结束后拿到完整消息与 Token 用量统计 |
| `stream.with_update_gate(predicate)` | 仅当 `predicate(update)` 返回 `True` 时才向下游消费者发出增量块 | 过滤掉内部思考过程或特定工具调用中间块 |
| `stream.with_result_gate()` | 在流式多轮工具调用循环中，**扣留中间轮次的流式输出**，仅流式输出最终轮次的回答 | 防止模型在调用工具前说的过渡话术（如“让我先查一下系统……”）过早暴露给最终用户 |
| `stream.buffer_updates(chunk_size=...)` | 将零碎的 Token 增量合并缓冲后再发出 | 降低 WebSocket / SSE 小包推送频率 |

---

### 3.5 结构化输出（Structured Outputs）

通过 Pydantic `BaseModel`（Python）或泛型 `RunAsync<T>`（C#），可以强制模型输出严格符合 Schema 的结构化对象，并直接通过 `response.value`（Python）或 `response.Result`（C#）读取反序列化后的强类型实例。

#### Python 示例

```python
from pydantic import BaseModel, Field
from agent_framework import Agent
from agent_framework.foundry import FoundryChatOptions

class ExpenseAuditResult(BaseModel):
    is_compliant: bool = Field(description="报销项是否完全符合差旅政策")
    policy_section: str = Field(description="引用的差旅政策章节编号与名称")
    max_allowed_usd: float = Field(description="政策允许的最高报销金额（美元）")
    required_approver: str = Field(description="所需审批人角色：Manager / Director / VP / Finance")
    reason: str = Field(description="合规判定详细说明")

agent = Agent[FoundryChatOptions](
    client=client,
    name="StructuredAuditor",
    instructions="严格按照公司差旅政策审核用户的报销申请，并输出结构化审核结论。",
)

# 方式 A：非流式获取结构化对象
response = await agent.run(
    "旧金山出差 2 晚，酒店总计花费 680 美元（不含税），单笔无其他费用。",
    options={"response_format": ExpenseAuditResult},
)
audit: ExpenseAuditResult = response.value
print(f"是否合规: {audit.is_compliant}, 审批人: {audit.required_approver}, 原因: {audit.reason}")

# 方式 B：流式传输并在流结束时解析结构化对象
stream = agent.run(
    "员工从西雅图飞往伦敦（航程 9.5 小时），申请预订商务舱机票。",
    stream=True,
    options={"response_format": ExpenseAuditResult},
)
async for update in stream:
    pass  # 可实时展示原始 JSON 流片段
final_resp = await stream.get_final_response()
flight_audit: ExpenseAuditResult = final_resp.value
```

#### C# / .NET 示例

```csharp
public record ExpenseAuditResult(
    bool IsCompliant,
    string PolicySection,
    double MaxAllowedUsd,
    string RequiredApprover,
    string Reason);

// 直接使用泛型 RunAsync<T> 自动生成 JSON Schema 并反序列化
AgentResponse<ExpenseAuditResult> response = await agent.RunAsync<ExpenseAuditResult>(
    "旧金山出差 2 晚，酒店总计花费 680 美元（不含税）。");

ExpenseAuditResult audit = response.Result;
Console.WriteLine($"Compliant: {audit.IsCompliant}, Approver: {audit.RequiredApprover}");
```

---

## 4. 核心配置详解（二）：工具系统（Tools）、人工审批（HITL）与 MCP 集成

### 4.1 本地函数工具 `@tool` 与 `FunctionInvocationContext` 配置参数

在 Python 中，`@tool` 装饰器将普通同步/异步函数封装为 `FunctionTool`：

| `@tool(...)` 参数 | 类型 | 默认值 | 详细说明 |
| :--- | :--- | :--- | :--- |
| `name` | `str \| None` | 函数名 `__name__` | 暴露给大模型的工具名称（须符合 `^[a-zA-Z0-9_-]+$`） |
| `description` | `str \| None` | 函数 Docstring | 工具用途描述，模型据此决定何时调用该工具 |
| `approval_mode` | `"never_require" \| "always_require"` | `"never_require"` | 是否在每次执行前强制触发 HITL 人工审批挂起 |
| `schema` | `type[BaseModel] \| dict \| None` | 自动从类型注解推导 | 显式覆盖参数 JSON Schema |
| `result_parser` | `Callable[[Any], str] \| None` | 内置序列化器 | 自定义将函数返回值转换为发回给模型的文本格式 |

**运行时上下文注入（`FunctionInvocationContext`）**：
如果函数签名中包含 `ctx: FunctionInvocationContext` 参数，框架**不会**将其暴露在发给模型的 JSON Schema 中，而是在执行时自动注入当前调用的上下文：
- `ctx.function`：当前 `FunctionTool` 定义；
- `ctx.arguments`：模型传入的参数字典；
- `ctx.kwargs`：调用 `await agent.run(..., function_invocation_kwargs={"tenant_id": "t-01", "auth_token": "..."})` 时传入的业务侧安全参数（**绝不经过大模型上下文**，非常适合传递租户 ID、数据库连接或用户身份凭证）。

---

### 4.2 函数调用循环保护与并发控制（`function_invocation_configuration`）

为防止模型陷入工具调用死循环、并发踩踏或泄露内部堆栈，可通过客户端的 `function_invocation_configuration` 属性进行精细管控：

```python
# 配置工具调用循环保护参数
client.function_invocation_configuration["max_iterations"] = 5              # 单次 run 最多允许几轮“模型->工具->模型”往返（默认 40）
client.function_invocation_configuration["max_function_calls"] = 20         # 单次 run 累计最多允许执行的工具调用总次数
client.function_invocation_configuration["max_duration_seconds"] = 30.0     # 工具调用循环的最大总耗时上限（秒）
client.function_invocation_configuration["allow_concurrent_invocation"] = True  # 当模型单轮返回多个工具调用时，是否并发执行（设为 False 强制串行）
client.function_invocation_configuration["include_detailed_errors"] = False # 生产环境务必保持 False，避免将内部异常敏感堆栈暴露给模型
client.function_invocation_configuration["terminate_on_unknown_calls"] = False  # 遇到未注册工具名时是直接终止还是向模型返回提示
client.function_invocation_configuration["disable_approval_response_binding"] = False  # 保持 False，强制校验审批响应必须匹配同一 AgentSession 中挂起的请求
```

---

### 4.3 敏感工具人工审批（HITL）安全绑定机制

在生产多租户系统中，处理工具审批（Tool Approvals）必须遵循以下安全准则：
1. **默认启用会话审批绑定（`disable_approval_response_binding = False`）**：框架在发出 `user_input_requests` 时，会将待审批的 `call_id`、工具名与参数记录在当前 `AgentSession` 的状态中。当客户端发回 `function_approval_response` 时，框架会严格比对 `session` 中的挂起请求，**忽略任何凭空伪造的审批响应，也不会信任客户端响应中篡改的工具名或参数**。
2. **必须携带原 `session` 恢复运行**：如果未传入同一个 `AgentSession`（或反序列化恢复后的 `AgentSession`），当 `disable_approval_response_binding` 为 `False` 时，框架将拒绝执行该工具。

---

### 4.4 本地与远端 MCP（Model Context Protocol）深度配置

Microsoft Agent Framework 同时支持 **应用侧直接连接 MCP Server**（通过 Python `mcp>=2.2.0,<3` 或 .NET `ModelContextProtocol`）和 **Foundry / OpenAI 服务端托管调用 MCP（Hosted MCP）**。

#### 三种 MCP 接入模式对比与配置表

| 特性 / 参数 | `MCPStdioTool`（本地子进程 MCP） | `MCPStreamableHTTPTool`（应用侧直连 HTTP MCP） | `client.get_mcp_tool(...)`（云端托管 Hosted MCP） |
| :--- | :--- | :--- | :--- |
| **执行发起方** | 本地应用启动子进程（通过 `stdin/stdout` 通信） | 本地应用进程直接向远端 MCP URL 发起 HTTP 请求 | 模型服务端（如 Foundry / OpenAI）直接请求远端 MCP URL |
| **网络可达性要求** | 本地机器安装了 `npx` / `uvx` 或二进制程序 | 本地应用容器可访问内网/公网 MCP Server（**支持 VNet 内部私有 MCP**） | 远端 MCP Server 必须具备公网或受信任端点可达性 |
| **核心构造参数** | `name`, `command`, `args`, `env`, ` approval_mode` | `name`, `url`, `static_headers`, `header_provider`, `mcp_client`, `request_timeout`, `max_discovery_pages`, `max_discovery_items`, `approval_mode` | `name`, `url`, `headers`, `allowed_tools`, `approval_mode`, `description` |
| **OpenTelemetry 链路透传** | ✅ 自动通过 `params._meta` (`traceparent`, `tracestate`, `baggage`) 注入 W3C Trace 上下文 | ✅ 自动通过 `params._meta` 注入 W3C Trace 上下文 | 由云端服务托管记录 |

#### （1）应用侧直连 Streamable HTTP MCP（含动态 Per-Run 认证 Header 与发现限流）

```python
from agent_framework import Agent, MCPStdioTool, MCPStreamableHTTPTool

# 1. 连接远程 Streamable HTTP MCP Server，并根据每次 run 的上下文动态注入 Bearer Token
mcp_http_tool = MCPStreamableHTTPTool(
    name="contoso_expense_mcp",
    url="https://mcp.internal.contoso.com/expense/mcp",
    static_headers={"X-Client-App": "travel-assistant"},
    header_provider=lambda ctx: {
        "Authorization": f"Bearer {ctx.get('user_jwt_token', '')}",
        "X-Tenant-Id": str(ctx.get("tenant_id", "default")),
    },
    request_timeout=30,          # 单次工具调用超时（秒）
    max_discovery_pages=20,      # 限制分页发现最大页数（默认 100），防范恶意/异常 MCP 无限分页耗尽内存
    max_discovery_items=200,     # 限制发现的工具/提示词最大条目数（默认 1000）
    approval_mode={              # 支持按工具名细粒度配置审批策略
        "always_require_approval": ["approve_wire_transfer", "delete_expense_report"],
        "never_require_approval": ["get_expense_status", "list_cost_centers"],
    },
)

# 2. 连接本地 Stdio MCP Server
mcp_stdio_tool = MCPStdioTool(
    name="filesystem_mcp",
    command="npx",
    args=["-y", "@modelcontextprotocol/server-filesystem", "/tmp/travel-docs"],
)

# 使用 async with 自动管理 MCP 连接生命周期
async with mcp_http_tool, mcp_stdio_tool:
    agent = Agent(
        client=client,
        name="McpEnabledAgent",
        instructions="使用 MCP 工具查询差旅成本中心与报销单状态。",
        tools=[mcp_http_tool, mcp_stdio_tool],
    )
    response = await agent.run(
        "查询报销单 EXP-2026-009 的审批进度。",
        function_invocation_kwargs={
            "user_jwt_token": "<runtime-oauth-token>",
            "tenant_id": "contoso-us",
        },
    )
```

#### （2）云端托管 Hosted MCP 配置

```python
# 由 Foundry / OpenAI Responses 服务端直接调用远程 MCP
hosted_learn_mcp = client.get_mcp_tool(
    name="Microsoft_Learn_MCP",
    url="https://learn.microsoft.com/api/mcp",
    allowed_tools=["microsoft_docs_search", "microsoft_docs_fetch"],
    approval_mode="never_require",
)

agent = Agent(
    client=client,
    instructions="使用 Microsoft Learn MCP 查询官方文档。",
    tools=[hosted_learn_mcp],
)
```

---

### 4.5 托管内置工具（Code Interpreter、File Search、Web Search）

当使用 `FoundryChatClient` 或 `OpenAIChatClient` 时，可直接挂载云端托管沙箱工具：

```python
code_tool = client.get_code_interpreter_tool()
web_search_tool = client.get_web_search_tool()
file_search_tool = client.get_file_search_tool(vector_store_ids=["vs_abc123"])

agent = Agent(
    client=client,
    instructions="你可以搜索网页、检索向量库并运行 Python 代码进行财务测算。",
    tools=[code_tool, web_search_tool, file_search_tool],
)
```

---

## 5. 核心配置详解（三）：会话（Sessions）、记忆（Memory）与上下文压缩（Compaction）

### 5.1 `AgentSession` 双轨机制与多租户安全守则

`AgentSession` 包含三个核心字段：
1. `session_id`：本地会话唯一标识；
2. `service_session_id`：远端服务侧会话/线程 ID（如 Foundry Conversation ID 或 Responses ID）；
3. `state`（C# 中为 `StateBag`）：供各 `HistoryProvider` 与 `ContextProvider` 按各自的 `source_id` / `StateKey` 隔离存储本会话状态的字典。

> 🔒 **多租户安全红线**：
> 当使用 `AgentSession.from_dict(data)` 从客户端请求或外部存储反序列化会话时，**绝不能直接信任客户端传入的 `service_session_id`**。攻击者可能篡改 `service_session_id` 指向其他用户的云端会话。务必在服务端将该 `session_id` 与当前登录用户的 `user_id` / `tenant_id` 进行归属权校验！

---

### 5.2 历史与上下文提供程序（History & Context Providers）配置矩阵

> ⚠️ **黄金法则**：一个 Agent 可以同时挂载多个 `ContextProvider`，但**最多只能有一个 `HistoryProvider` 开启 `load_messages=True`**，否则会导致对话历史被重复加载翻倍。

| Provider 名称 | 所属包 / 命名空间 | 角色定位 | 核心配置参数与说明 |
| :--- | :--- | :--- | :--- |
| `InMemoryHistoryProvider` | `agent_framework` | 本地内存对话历史 | `source_id="memory"`, `load_messages=True`。序列化 `AgentSession` 时对话历史会一并保存在 `session.state` 中 |
| `FoundryMemoryProvider` | `agent_framework.foundry` / `Microsoft.Agents.AI.Foundry` | **Foundry 云端长期记忆**（自动提取用户画像与跨会话事实） | `project_client`, `memory_store_name`, `scope`（**必须按认证后的用户/租户 ID 隔离，如 `f"user:{user_id}"`**）, `update_delay` |
| `FileMemoryProvider` | `agent_framework` / `Microsoft.Agents.AI` | **结构化文件长期记忆**（模型通过 `file_memory_*` 工具自主读写 Markdown 记忆笔记） | `store=FileSystemAgentFileStore(root_dir)`，可选 `scope`（跨会话共享同一记忆命名空间）。*注：旧版 `MemoryContextProvider` 已弃用，请统一使用 `FileMemoryProvider`* |
| `AzureAISearchContextProvider` (Foundry IQ) | `agent-framework-azure-ai-search` | 企业级知识库检索增强（支持 `semantic` 混合搜索与 `agentic` 知识库模式） | `endpoint`, `index_name` / `knowledge_base_name`, `mode="semantic" \| "agentic"`, `credential` |
| `RedisHistoryProvider` / `RedisContextProvider` | `agent-framework-redis` | 基于 Redis 的高性能分布式会话历史与向量记忆 | `redis_url`, `session_id`, `ttl` |
| `CosmosHistoryProvider` | `agent-framework-cosmos` | 基于 Azure Cosmos DB 的企业级持久化会话历史 | `endpoint`, `database_name`, `container_name`, `credential` |
| `Mem0ContextProvider` / `Neo4jContextProvider` | `agent-framework-mem0` / `neo4j` | 外部语义图谱记忆与个性化记忆集成 | 对接 Mem0 或 Neo4j 知识图谱 |

#### 配置 `FoundryMemoryProvider` 与 `FileMemoryProvider` 示例

```python
from pathlib import Path
from agent_framework import Agent, FileMemoryProvider, FileSystemAgentFileStore, InMemoryHistoryProvider
from agent_framework.foundry import FoundryMemoryProvider

# 1. 本地文件记忆存储（模型可自主调用 file_memory_write / file_memory_read 等工具记录笔记）
file_store = FileSystemAgentFileStore(Path("./workspace_memory"))
file_memory = FileMemoryProvider(store=file_store, scope="user_alice")

# 2. 组装具有会话历史 + 跨会话文件记忆的 Agent
agent = Agent(
    client=client,
    name="PersonalTravelAssistant",
    instructions="记住用户的舱位偏好、常旅客卡号与饮食习惯，并在后续咨询中自动应用。",
    context_providers=[
        InMemoryHistoryProvider("history", load_messages=True),
        file_memory,
    ],
)
```

---

### 5.3 上下文压缩策略（Compaction Strategies）详细配置

当 Agent 维护本地内存历史（`InMemoryHistoryProvider`）并进行长程多轮工具调用时，Token 消耗会迅速膨胀甚至撑爆上下文窗口。Agent Framework 提供了基于**原子消息组（`MessageGroup`：确保 `Assistant ToolCall` 与对应的 `Tool Result` 绝不被拆散）**的压缩框架。

> ℹ️ **适用范围说明**：Compaction 仅对**应用侧维护历史**（如 `InMemoryHistoryProvider`）生效；如果使用服务端全托管历史（如 `FoundryAgent` 远端线程或 Responses API 仅依赖服务端 `store=True` 而不传本地历史），上下文由服务端管理。

#### 五大内置 Compaction 策略对比表

| 策略类名（Python / C#） | 压缩机制 | 核心参数（Python / C#） | 推荐适用场景 |
| :--- | :--- | :--- | :--- |
| **`ToolResultCompactionStrategy`** | 将旧的“工具调用 + 冗长工具返回结果”折叠为一行简短摘要（如 `[Tool results: get_weather: sunny]`），保留用户与助手正文 | Python: `keep_last_tool_call_groups=1`<br/>C#: `trigger`, `minimumPreserved: 2` | **首选第一道压缩策略**：清除历史网页抓取、大文件读取或 SQL 查询返回的巨量旧 JSON |
| **`SummarizationStrategy`** / `SummarizationCompactionStrategy` | 调用轻量级 LLM 将早期多轮对话浓缩为一条高密度 `[Summary]` 消息 | Python: `client`, `max_n`, `compact_to`<br/>C#: `chatClient`, `trigger`, `minimumPreserved` | 既要大幅削减 Token，又不能丢失早期对话中的关键事实、决策和约束 |
| **`SlidingWindowStrategy`** / `SlidingWindowCompactionStrategy` | 严格保留最近 N 个非系统消息组（或最近 N 个完整用户 Turn），直接剔除更早的历史 | Python: `keep_last_groups=20`<br/>C#: `trigger: CompactionTriggers.TurnsExceed(4)` | 对话轮次固定、只需近期上下文的客服或命令助手 |
| **`TruncationStrategy`** / `TruncationCompactionStrategy` | 当总 Token 数或消息数超过 `max_n` 时，从最老的非系统消息组开始整组丢弃，直到降至 `compact_to` | Python: `max_n=32_000`, `compact_to=16_000`, `tokenizer=CharacterEstimatorTokenizer()` | **兜底硬限流策略（Hard Backstop）**：确保绝对不会触发模型 Context Length Exceeded 报错 |
| **`PipelineStrategy`** / `PipelineCompactionStrategy` | 按顺序串联多个压缩策略（如：先折叠旧工具结果 -> 若仍超标则 LLM 摘要 -> 最后硬截断兜底） | `strategies=[tool_strategy, summary_strategy, truncation_strategy]` | **生产级长程 Agent 最佳实践** |

#### Python 组合压缩管道实战代码

```python
from agent_framework import (
    Agent,
    CharacterEstimatorTokenizer,
    InMemoryHistoryProvider,
    PipelineStrategy,
    ToolResultCompactionStrategy,
    TruncationStrategy,
)

# 组合两级压缩管道：优先折叠除最近 2 次以外的工具输出；若总 Token 仍超 16000，则截断至 8000 Token
compaction_pipeline = PipelineStrategy(
    strategies=[
        ToolResultCompactionStrategy(keep_last_tool_call_groups=2),
        TruncationStrategy(
            max_n=16_000,
            compact_to=8_000,
            tokenizer=CharacterEstimatorTokenizer(),
        ),
    ]
)

agent = Agent(
    client=client,
    name="CompactTravelAgent",
    instructions="你是差旅审计专家。",
    context_providers=[
        InMemoryHistoryProvider(
            "history",
            load_messages=True,
            compaction_strategy=compaction_pipeline,
        )
    ],
)
```

---

## 6. 核心配置详解（四）：中间件管道（Middleware Pipeline）与 FIDES 安全护栏

### 6.1 三层中间件拦截模型

Microsoft Agent Framework 采用经典的**洋葱模型（Onion Pipeline）**，支持在三个不同粒度挂载中间件：

```mermaid
sequenceDiagram
    participant App as 业务调用方 (agent.run)
    participant AM as 1. Agent Middleware (AgentContext)
    participant CM as 2. Chat Middleware (ChatContext)
    participant LLM as 大模型服务 (Foundry / OpenAI / Claude)
    participant FM as 3. Function Middleware (FunctionInvocationContext)
    participant Tool as 本地/MCP 工具函数

    App->>AM: 输入消息 + Session
    Note over AM: 权限校验 / PII 脱敏 / 提示词注入防护
    AM->>CM: call_next()
    Note over CM: 修改请求参数 / 注入额外 Header / Token 预算统计
    CM->>LLM: 发送模型请求
    LLM-->>CM: 返回 Tool Call 请求
    CM->>FM: 触发工具执行循环
    Note over FM: 工具级鉴权 / 参数审计 / 缓存命中短路 / 耗时监控
    FM->>Tool: call_next()
    Tool-->>FM: 工具原始返回值
    FM-->>CM: 加工后的工具结果
    CM->>LLM: 携带工具结果再次请求模型
    LLM-->>CM: 最终模型响应
    CM-->>AM: 汇总 AgentResponse
    Note over AM: 输出合规审查 / 审计落库
    AM-->>App: 返回最终 AgentResponse
```

---

### 6.2 三类中间件编写与注册实战（Python & C#）

中间件可以通过 `@agent_middleware`、`@function_middleware`、`@chat_middleware` 装饰器定义为函数，或继承 `AgentMiddleware`、`FunctionMiddleware`、`ChatMiddleware` 基类。
- **Agent 级全局生效**：传入 `Agent(..., middleware=[...])`；
- **单次运行临时生效**：传入 `await agent.run(..., middleware=[...])`。

```python
import time
from collections.abc import Awaitable, Callable
from agent_framework import (
    Agent,
    AgentContext,
    AgentResponse,
    ChatContext,
    FunctionInvocationContext,
    Message,
    agent_middleware,
    chat_middleware,
    function_middleware,
)

# 1. Agent 级中间件：输入安全护栏（遇到违规词直接短路拦截，不调用大模型）
@agent_middleware
async def content_guardrail_middleware(
    context: AgentContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    last_text = context.messages[-1].text if context.messages else ""
    if "伪造发票" in last_text or "虚假报销" in last_text:
        # 直接覆盖 context.result 并跳过 call_next() 实现短路返回
        context.result = AgentResponse(
            messages=[Message(role="assistant", contents=["⚠️ 检测到违反财务合规底线的请求，已拒绝执行。"])]
        )
        return
    await call_next()

# 2. Function 级中间件：审计每个工具调用的参数与耗时
@function_middleware
async def tool_audit_middleware(
    context: FunctionInvocationContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    start = time.perf_counter()
    print(f"[Tool Audit] 开始调用 {context.function.name}, 参数={context.arguments}")
    await call_next()
    elapsed = (time.perf_counter() - start) * 1000
    print(f"[Tool Audit] 完成调用 {context.function.name} ({elapsed:.1f}ms), 结果={context.result}")

# 3. Chat 级中间件：拦截最底层发往 LLM 的请求与响应
@chat_middleware
async def token_logger_middleware(
    context: ChatContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    await call_next()
    if context.result and context.result.usage_details:
        print(f"[LLM Usage] {context.result.usage_details}")

agent = Agent(
    client=client,
    instructions="你是合规报销助手。",
    tools=[check_hotel_limit],
    middleware=[content_guardrail_middleware, tool_audit_middleware, token_logger_middleware],
)
```

---

### 6.3 基于 FIDES 的信息流控制安全机制（`agent-framework-fides`）

当智能体读取外部不可信数据（如外部邮件、网页、第三方文档）并拥有高权限工具（如发送邮件、发起转账）时，面临严重的**间接提示词注入（Indirect Prompt Injection）**风险。
Agent Framework 提供了 `agent-framework-fides` 扩展包，基于 **FIDES（Flow Integrity & Confidentiality Enforcement System）信息流控制（IFC）** 为每条数据和工具打上保密性（Confidentiality）与完整性（Integrity）安全标签，利用确定性的格策略（Lattice Policy）阻止不可信输入驱动高危工具调用：

```bash
pip install agent-framework-fides
```

---

## 7. 核心配置详解（五）：Agent Harness（开箱即用的长程自主任务脚手架）

### 7.1 什么是 Agent Harness？

普通 `Agent` 只负责“接收消息 -> 调用工具 -> 返回回答”的基础循环。而在面对**几十步以上的复杂软件工程、深度调研、多文件报表生成或自动化运维**任务时，智能体需要一整套运行时脚手架（Scaffolding）：
- **规划与执行双模式切换**（`plan` 只读调研规划模式 vs `execute` 完整执行模式）；
- **结构化待办任务管理**（`todo_*` 工具集，实时追踪完成进度与阻塞项）；
- **自动上下文窗口压缩**（防止长任务爆 Token）；
- **会话级与跨会话文件记忆**（`file_memory_*`）；
- **受控的工作区文件读写与正则检索**（`file_access_read_lines`、`file_access_replace_lines`、`file_access_grep`、`file_access_glob`）；
- **按需渐进式加载 `SKILL.md` 领域技能包**（`AgentSkillsProvider`）；
- **后台子智能体并发委派**（`BackgroundAgents`，包含 `agent_start`、`agent_status`、`agent_send`）；
- **高危工具白名单自动审批规则**（`auto_approval_rules`）与**完成度自检闭环（Bounded Looping）**。

**Agent Harness**（Python: `create_harness_agent` / C#: `chatClient.AsHarnessAgent(...)` / Go: `harness.NewAgent`）将上述全套能力打包为一个开箱即用的高级智能体运行时！

```mermaid
flowchart LR
    Input["复杂长程任务输入"] --> Mode["1. Agent Mode<br/>(Plan 规划 / Execute 执行)"]
    Mode --> Todo["2. Todo Provider<br/>(任务拆解与状态流转)"]
    Todo --> Exec["3. 能力提供层<br/>• FileMemory (记忆笔记)<br/>• FileAccess (读写/Grep)<br/>• Skills (SKILL.md)<br/>• BackgroundSubagents<br/>• Shell / WebSearch"]
    Exec --> Approval["4. Auto Approval Rules<br/>(白名单自动放行 + 敏感拦截)"]
    Approval --> Compact["5. Post-Run Compaction<br/>(自动折叠工具结果与截断)"]
    Compact --> Loop{"6. Completion Check<br/>(是否完成所有目标?)"}
    Loop -- 未完成且未达 max_iterations --> Mode
    Loop -- 已完成 --> Output["返回最终交付物"]
```

---

### 7.2 `create_harness_agent` 内置 Provider 注入工具清单与全参数详表

#### （1）Harness 各内置 Provider 自动注入的工具清单（Python `1.26.0` 实测）

| 内置 Provider | 注入的工具函数名称 | 默认审批策略 | 核心行为与工程细节 |
| :--- | :--- | :--- | :--- |
| **`TodoProvider`** | `todos_add`, `todos_complete`, `todos_remove`, `todos_get_remaining`, `todos_get_all` | `never_require` | 在会话内维护结构化待办列表（支持批量添加、传入完成原因 `reason` 核销、查询剩余未完成项） |
| **`AgentModeProvider`** | `mode_set`, `mode_get` | `never_require` | 默认包含 `plan` 与 `execute` 两种模式：**默认初始模式为 `plan`**（先提问澄清并等待用户批准计划）；若用于无人值守或 Handoff 后端专家，建议传入 `AgentModeProvider(default_mode="execute")` |
| **`FileMemoryProvider`** | `file_memory_write`, `file_memory_read`, `file_memory_delete`, `file_memory_ls`, `file_memory_replace`, `file_memory_replace_lines`, `file_memory_grep` | `never_require` | 按 `session_id`（或显式 `scope`）隔离目录，供模型自主读写 Markdown 记忆笔记（如 `memories.md`、`audit_summary.md`） |
| **`FileAccessProvider`** | `file_access_read_lines`, `file_access_write`, `file_access_replace_lines`, `file_access_grep`, `file_access_glob`, `file_access_ls`, `file_access_delete` | 可通过 `file_access_disable_*_tool_approval` 或 `auto_approval_rules` 控制 | `file_access_read_lines` 返回 `行号\t内容`；`file_access_replace_lines` 强制校验 `expected_line` 原文防止陈旧行号误改；`file_access_grep` 内置 256 字符正则上限与 10 秒超时预算 |

#### （2）`create_harness_agent` / `HarnessAgentOptions` 全参数配置详表

| 功能模块 | Python `create_harness_agent(...)` 参数 | C# `HarnessAgentOptions` 属性 | 默认行为与配置说明 |
| :--- | :--- | :--- | :--- |
| **基础与雙层指令** | `client`, `name`, `description`, `harness_instructions`, `agent_instructions`, `tools`, `default_options`, `middleware` | `ChatOptions`, `Name`, `Description`, `HarnessInstructions`, `AIContextProviders` | `harness_instructions`（脚手架运行准则，未传时使用 `DEFAULT_HARNESS_INSTRUCTIONS`）排在 `agent_instructions`（业务领域指令）之前 |
| **Plan / Execute 模式** | `mode_provider=AgentModeProvider(default_mode="execute")`<br/>`disable_mode: bool = False` | `AgentModeProviderOptions`<br/>`DisableAgentModeProvider` | **默认开启（初始为 `plan` 模式）**。单轮自主执行场景请显式传入 `AgentModeProvider(default_mode="execute")` |
| **Todo 任务追踪** | `todo_provider=...`<br/>`disable_todo: bool = False` | `DisableTodoProvider` | **默认开启**。自动向模型暴露 `todos_*` 待办拆解与状态流转工具 |
| **文件记忆 (File Memory)** | `file_memory_store=FileSystemAgentFileStore(...)`<br/>`disable_file_memory: bool = False` | `FileMemoryStore`<br/>`DisableFileMemory` | **默认开启**。默认存储在 `{cwd}/agent-file-memory` 并按 Session 隔离目录；容器环境建议指向 `/tmp/...` 可写目录 |
| **上下文自动压缩** | `max_context_window_tokens: int \| None`<br/>`max_output_tokens: int \| None`<br/>`before_compaction_strategy=...`<br/>`after_compaction_strategy=...`<br/>`disable_compaction: bool = False` | `MaxContextWindowTokens`<br/>`MaxOutputTokens`<br/>`DisableCompaction` | 设置窗口上限后自动启用 `ContextWindowCompactionStrategy`（模型调用前压缩）与 `CompactionProvider`（回合结束后持久化压缩） |
| **工作区文件访问** | `file_access_store=FileSystemAgentFileStore(root)`<br/>`file_access_session_scoped: bool = False`<br/>`file_access_disable_write_tools: bool = False`<br/>`file_access_disable_readonly_tool_approval: bool = False`<br/>`file_access_disable_write_tool_approval: bool = False` | `FileAccessStore`<br/>`FileAccessProviderOptions` | **显式开启（Opt-in）**。建议生产开启 `file_access_session_scoped=True` 实现会话级沙箱目录隔离 |
| **Agent Skills (`SKILL.md`)** | `skills_paths: str \| Path \| Sequence[str \| Path]`<br/>`skills_provider=...` | `AgentSkillsSource`<br/>`DisableAgentSkillsProvider` | 扫描指定目录下的 `SKILL.md` 技能清单，初始仅注入轻量元数据，运行时按需加载完整技能正文 |
| **后台子智能体委派** | `background_agents: Sequence[SupportsAgentRun]`<br/>`background_agents_instructions: str \| None`<br/>`background_agents_wait_timeout_seconds: int = 300` | `BackgroundAgents`<br/>`BackgroundAgentsProviderOptions` | **显式开启（Opt-in）**。允许主 Harness 异步启动并协调多个专业子 Agent |
| **Shell 命令执行** | `shell_executor=...`<br/>`shell_environment_provider_options=...` | 自定义 Shell 工具 | **显式开启（Opt-in）**。配合 `agent-framework-tools` 在受控目录与超时限制下执行本地命令 |
| **自动审批白名单** | `disable_tool_auto_approval: bool = False`<br/>`auto_approval_rules: Sequence[ToolApprovalRuleCallback]` | `DisableToolAutoApproval`<br/>审批规则中间件 | 默认挂载 `ToolApprovalMiddleware`（最外层），支持会话内 Standing Approval 与白名单自动放行规则 |
| **有界自检循环 (Looping)** | `loop_should_continue: ShouldContinueCallable`<br/>`loop_next_message: NextMessageCallable`<br/>`loop_max_iterations: int \| None = 10`<br/>`loop_return_final_only: bool = False` | `LoopEvaluators` | 当 `loop_should_continue` 谓词返回 `True`（如 `todos_remaining` 未清零）时，通过 `AgentLoopMiddleware` 自动重入驱动下一轮迭代 |

---

### 7.3 Harness Agent 完整配置实战代码

```python
from pathlib import Path
from agent_framework import (
    Agent,
    AgentModeProvider,
    FileSystemAgentFileStore,
    create_harness_agent,
    todos_remaining,
    todos_remaining_message,
)

# 1. 定义可供主 Harness 异步委派的后台专家子 Agent
policy_subagent = Agent(
    client=client,
    name="policy_specialist",
    description="专门核查 Contoso 差旅政策细则与特殊地区豁免条款的专家子智能体。",
    instructions="请根据差旅政策回答主智能体委派的合规核查问题。",
    tools=[check_hotel_limit],
)

# 2. 创建全功能 Harness Agent
workspace_dir = Path("/tmp/travel_concierge_harness")

harness_agent = create_harness_agent(
    client=client,
    name="travel_audit_harness",
    harness_instructions=(
        "执行复杂差旅审计时：\n"
        "1. 先调用 `todos_add` 制定分步审计计划；\n"
        "2. 调用合规工具核算数据，并将结论写入会话记忆 `file_memory_write`（`audit_summary.md`）；\n"
        "3. 调用 `todos_complete` 核销所有待办项后输出最终审计报告。"
    ),
    agent_instructions="你是 Contoso 首席差旅合规审计官。",
    tools=[check_hotel_limit],
    max_context_window_tokens=128_000,
    max_output_tokens=16_384,
    mode_provider=AgentModeProvider(default_mode="execute"),
    file_memory_store=FileSystemAgentFileStore(workspace_dir / "memory"),
    file_access_store=FileSystemAgentFileStore(workspace_dir / "workspace"),
    file_access_session_scoped=True,   # 每个 Session 分配独立子目录，防止跨用户文件串读
    file_access_disable_readonly_tool_approval=True,
    file_access_disable_write_tool_approval=True,
    disable_web_search=True,
    skills_paths=["./.agents/skills"], # 自动发现本地技能包
    background_agents=[policy_subagent],
    loop_should_continue=todos_remaining,
    loop_next_message=todos_remaining_message,
    loop_max_iterations=5,
    loop_return_final_only=True,
)

session = harness_agent.create_session()
result = await harness_agent.run(
    "请审核员工张三的伦敦 5 天出差计划（商务舱往返 $4200，酒店 $340/晚，客户晚宴 $120/人共 4 人），并生成审计备忘录。",
    session=session,
)
print(result.text)
```

---

### 7.4 生态中三种“Harness”概念的深度辨析

在 Microsoft Agent 生态中，共有三个名称带有 **Harness** 的能力，架构边界如下：

| 维度 | 1. Agent Framework 内置 `HarnessAgent` | 2. 外部编码底座适配器 (`GitHubCopilotAgent`) | 3. Foundry 云端 `Managed Copilot Harness` |
| :--- | :--- | :--- | :--- |
| **入口 / 声明方式** | Python `create_harness_agent()` / C# `AsHarnessAgent()` | `agent-framework-github-copilot` 扩展包 | `azure.yaml` 中 `kind: prompt` + `harness.type: microsoft_copilot_preview` |
| **谁拥有执行循环** | **Agent Framework 本地代码**（组合 `TodoProvider`、`FileMemoryProvider`、`CompactionProvider` 等） | **GitHub Copilot CLI / SDK** 驱动底层编码循环，Framework 提供统一接口与可观测性 | **Foundry 云端全托管**（零 Python/C# 业务代码，无需容器与 ACR） |
| **可搭配模型** | 任意 `ChatClient`（Foundry、OpenAI、Anthropic、Ollama 等） | GitHub Copilot 支持的模型 | Foundry 项目中部署的模型 |
| **与多智能体编排结合** | 可直接作为 `HandoffBuilder` / `SequentialBuilder` 等编排器中的重装专家节点 | 可作为编码专家节点接入编排 | 通过 A2A 或 Agent 工具远程调用 |

---

## 8. 核心配置详解（六）：工作流引擎（Workflows）与五大编排模式（Orchestrations）

当业务流程包含确定的阶段划分、并行分支、条件路由、持久化断点续跑（Checkpointing）或多角色协同决策时，使用 **Workflows**。Agent Framework 提供**两套互补的工作流编程模型**以及 **5 种开箱即用的多智能体编排器**。

### 8.1 声明式函数工作流（Functional Workflows，Python 专属 `@workflow` & `@step`）

如果你希望直接使用**原生 Python 控制流（`if/else`、`for` 循环、`try/except`、`asyncio.gather`）**编写工作流，同时自动获得**步骤级 Checkpoint 持久化、断点重放缓存（`replay_key`）和 `ctx.request_info()` 人工审批挂起**能力，使用 `@workflow` 与 `@step`：

```python
import asyncio
from agent_framework.workflows import (
    InMemoryCheckpointStorage,
    RunContext,
    WorkflowRunState,
    step,
    workflow,
)

@step
async def parse_expense_claim(claim_text: str) -> dict:
    """步骤 1：使用结构化 Agent 解析报销单文本。"""
    resp = await parser_agent.run(claim_text, options={"response_format": ExpenseAuditResult})
    return resp.value.model_dump()

@step(replay_key="policy_validation")
async def validate_policy(claim: dict, ctx: RunContext) -> dict:
    """步骤 2：校验政策，若金额超标则调用 ctx.request_info 暂停工作流等待 VP 审批。"""
    ctx.set_state("last_checked_claim", claim)
    if not claim["is_compliant"]:
        # 暂停工作流并向外部发出强类型审批请求；重放恢复时直接返回外部注入的审批决定
        vp_decision = await ctx.request_info(
            request_data={
                "prompt": f"报销项不合规（原因：{claim['reason']}），需要 {claim['required_approver']} 审批，是否特批通过？",
                "claim": claim,
            },
            response_type=bool,
        )
        claim["vp_approved"] = vp_decision
    else:
        claim["vp_approved"] = True
    return claim

@step
async def finalize_reimbursement(validated_claim: dict) -> str:
    """步骤 3：根据审批结果生成最终凭单。"""
    if validated_claim.get("vp_approved"):
        return f"✅ 报销单已获批入账（最高核准金额：${validated_claim['max_allowed_usd']}）"
    return "❌ 报销单被驳回。"

@workflow(name="expense_approval_workflow", description="差旅报销解析、合规校验与特批工作流")
async def expense_workflow(claim_text: str, ctx: RunContext) -> str:
    claim = await parse_expense_claim(claim_text)
    validated = await validate_policy(claim, ctx)
    return await finalize_reimbursement(validated)

# 运行并处理 Checkpoint 与 HITL 挂起恢复
async def run_functional_workflow() -> None:
    storage = InMemoryCheckpointStorage()
    result = await expense_workflow.run(
        "西雅图出差酒店每晚 320 美元，共 2 晚。",
        checkpoint_storage=storage,
    )

    # 若工作流因 ctx.request_info 挂起等待人工输入
    if result.get_final_state() == WorkflowRunState.IDLE_WITH_PENDING_REQUESTS:
        pending = result.get_request_info_events()
        responses = {}
        for event in pending:
            print(f"[工作流挂起等待审批] {event.data}")
            responses[event.request_id] = True  # VP 批准

        # 传入 responses 字典从断点无缝恢复执行（已完成的 parse_expense_claim 会直接命中缓存跳过）
        result = await expense_workflow.run(
            responses=responses,
            checkpoint_id=result.checkpoint_id,
            checkpoint_storage=storage,
        )

    print("工作流最终输出:", result.get_outputs())
```

---

### 8.2 图工作流（Graph Workflows：`WorkflowBuilder` 与 Pregel / BSP 超步模型）

在 Python、.NET 和 Go 三端均提供 `WorkflowBuilder`，用于构建有向图工作流（Directed Graph Workflows）：
- **核心组件**：
  - `Executor`（执行节点）：可以是 `AgentExecutor`（包装任意 `Agent`）、`FunctionExecutor`（通过 `@executor` 装饰的函数）或子类化 `Executor`（通过 `@handler` 定义强类型输入处理方法）；
  - `Edge`（有向边）：支持直连边（`add_edge`）、条件边（`add_edge(..., condition=...)`）、一对多扇出（`add_fan_out_edges`）与多对一扇入聚合（`add_fan_in_edges`）。
- **底层执行引擎（Pregel / Bulk Synchronous Parallel 超步模型）**：
  - 图工作流按离散的 **Superstep（超步）** 推进：当前超步内所有收到消息的 Executor 并行执行；所有节点发出的消息在超步末尾的**同步屏障（Synchronization Barrier）**处统一路由至下一超步的目标节点，并在每个超步边界自动保存 **Checkpoint**。
- **工作流即智能体（Workflow-as-Agent）**：
  - 任意构建好的 `Workflow` 均可调用 `workflow.as_agent(name="...")`（Python）或 `.AddAsAIAgent(...)`（C#），直接伪装成一个标准 `Agent` 嵌入更高层的编排或暴露给外部调用！

#### Python `WorkflowBuilder` 图编排示例

```python
from agent_framework import Executor, WorkflowBuilder, WorkflowContext, executor, handler

@executor(id="classify_expense")
async def classify_expense(raw_input: str, ctx: WorkflowContext[dict]) -> None:
    is_international = "伦敦" in raw_input or "东京" in raw_input
    await ctx.send_message({"text": raw_input, "is_international": is_international})

@executor(id="domestic_auditor")
async def domestic_auditor(data: dict, ctx: WorkflowContext[None, str]) -> None:
    resp = await domestic_agent.run(data["text"])
    await ctx.yield_output(f"[国内差旅审核结论] {resp.text}")

@executor(id="international_auditor")
async def international_auditor(data: dict, ctx: WorkflowContext[None, str]) -> None:
    resp = await intl_agent.run(data["text"])
    await ctx.yield_output(f"[国际差旅审核结论] {resp.text}")

# 使用 WorkflowBuilder 构建条件分支图
workflow = (
    WorkflowBuilder(start_executor=classify_expense)
    .add_edge(classify_expense, international_auditor, condition=lambda d: d["is_international"])
    .add_edge(classify_expense, domestic_auditor, condition=lambda d: not d["is_international"])
    .build()
)

# 方式 A：直接运行图工作流
events = await workflow.run("申请报销去伦敦参加技术峰会的机票与签证费用。")
print(events.get_outputs())

# 方式 B：将整个工作流包装为一个标准 Agent 使用
workflow_agent = workflow.as_agent(name="UnifiedExpenseRouterAgent")
```

---

### 8.3 五大内置多智能体编排模式（Multi-Agent Orchestrations）全解

Agent Framework 在 `agent_framework.orchestrations`（Python）与 `Microsoft.Agents.AI.Workflows`（C#）中内置了 5 种经典多智能体编排拓扑，无需手工连边即可一键构建：

| 编排模式 | Python Builder 类 | C# Builder API | 核心机制与拓扑图 | 典型适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **1. Sequential（顺序流水线）** | `SequentialBuilder(participants=[...]).build()` | `AgentWorkflowBuilder.BuildSequential(agents)` | `A -> B -> C`：每个 Agent 依次处理并追加对话上下文（支持混编自定义 `Executor`） | 起草 -> 合规初审 -> 财务终审流水线 |
| **2. Concurrent（并发扇出/扇入）** | `ConcurrentBuilder(participants=[...]).build()` | `AgentWorkflowBuilder.BuildConcurrent(agents)` | 同一输入同时广播给所有参与 Agent 并行推理，最后由 Aggregator 汇总所有观点 | 机票查询 + 酒店比价 + 签证政策核查同时并行执行 |
| **3. Handoff（动态控制权移交）** | `HandoffBuilder(participants=[...]).with_start_agent(...).add_handoff(...).build()` | `AgentWorkflowBuilder.CreateHandoffBuilderWith(triage).WithHandoffs(...).Build()` | 去中心化网格（Mesh）：当前 Agent 根据意图直接调用 handoff 工具将整个对话控制权移交给专家 Agent；支持**交互模式**与 **`with_autonomous_mode()` 自主模式** | 智能客服分诊台（Triage -> 机票改签专家 / 报销退款专家 / 差旅政策专家） |
| **4. Group Chat（群聊协同）** | `GroupChatBuilder(participants=[...], selection_func=...).build()` | `AgentWorkflowBuilder.CreateGroupChatBuilderWith(...)` | 中心化发言人选择：由规则函数或轻量 Manager 决定下一轮由哪个 Agent 发言，共享同一群聊黑板 | 多角色头脑风暴、方案评审会、红蓝对抗辩论 |
| **5. Magentic（Magentic-One 规划驱动）** | `MagenticBuilder(participants=[...], manager_agent=..., max_round_count=10, max_stall_count=3, max_reset_count=2).build()` | `new MagenticWorkflowBuilder(managerAgent).AddParticipants(...).WithMaxRounds(10).Build()` | 源自 AutoGen **Magentic-One**：专用 Manager 维护任务事实表（Task Ledger）与进度账本（Progress Ledger），动态规划、派单、检测停滞并自动重规划（Replan），支持人工审批计划（Plan Review） | 开放式复杂研究、跨系统数据分析 + 编码计算联合攻关 |

#### Python 五大编排模式速查代码

```python
from agent_framework.orchestrations import (
    ConcurrentBuilder,
    GroupChatBuilder,
    HandoffBuilder,
    MagenticBuilder,
    SequentialBuilder,
)

# 1. Sequential 顺序流水线
seq_wf = SequentialBuilder(participants=[drafter_agent, policy_reviewer_agent, finance_approver_agent]).build()

# 2. Concurrent 并行多专家评估
conc_wf = ConcurrentBuilder(participants=[flight_agent, hotel_agent, meal_agent]).build()

# 3. Handoff 动态路由与控制权移交（含自主运行模式与终止条件）
handoff_wf = (
    HandoffBuilder(
        name="travel_support_handoff",
        participants=[triage_agent, flight_agent, hotel_agent, refund_agent],
    )
    .with_start_agent(triage_agent)
    .add_handoff(triage_agent, [flight_agent, hotel_agent, refund_agent])
    .add_handoff([flight_agent, hotel_agent, refund_agent], triage_agent)
    .with_autonomous_mode(turn_limit=8)
    .with_termination_condition(lambda conv: any("RESOLVED" in (m.text or "") for m in conv))
    .build()
)

# 4. Magentic 动态规划账本编排
magentic_wf = MagenticBuilder(
    participants=[researcher_agent, coder_agent],
    manager_agent=manager_agent,
    intermediate_output_from=[researcher_agent, coder_agent],  # 流式透出各专家中间结果
    max_round_count=10,   # 最大协调轮次
    max_stall_count=3,    # 允许连续无进展的最大轮次（触发 Replan）
    max_reset_count=2,    # 最大重规划重置次数
).build()
```

---

### 8.4 Harness Agent 与多智能体编排的协同关系与三种混合架构模式

在架构设计中，**Harness Agent** 与 **多智能体编排（Multi-Agent Orchestration）** 并非二选一，而是**“纵向单兵深度武装”与“横向团队协同拓扑”的正交组合**：
- **纵向（Harness Agent）**：解决**单个智能体**如何独立完成多步复杂任务（内置 `TodoProvider`、`AgentModeProvider`、`FileMemoryProvider`、`FileAccessProvider`、`CompactionProvider`）；
- **横向（Multi-Agent Orchestration）**：解决**多个智能体之间**如何按确定性图或动态意图交接控制权（`HandoffBuilder`、`SequentialBuilder`、`ConcurrentBuilder`、`GroupChatBuilder`、`MagenticBuilder`）。
- **类型契约无缝兼容**：`create_harness_agent()` 返回的对象本身就是标准 `Agent`（.NET 中 `HarnessAgent` 继承自 `AIAgent`），而 `Workflow` 也可通过 `workflow.as_agent()` 转为标准 `Agent`。因此两者可以任意嵌套组合。

```mermaid
flowchart TB
    subgraph Mode1["模式 1：外层多智能体编排 + 内层重度专家用 Harness（生产级推荐架构）"]
        direction LR
        T["triage_agent<br/>(轻量普通 Agent)"] -->|Handoff 路由| D["domestic_specialist<br/>(轻量普通 Agent)"]
        T -->|Handoff 路由| O["overseas_specialist<br/>(轻量普通 Agent)"]
        T -->|Handoff 路由| A["audit_specialist<br/>(重装 HarnessAgent:<br/>Todo + FileMemory + FileAccess + Compaction)"]
    end

    subgraph Mode2["模式 2：单 HarnessAgent 主导 + background_agents 星型异步委派"]
        direction LR
        H["主控 HarnessAgent<br/>(自持对话控制权与 Todo 计划)"] -->|agent_start / agent_status| B1["后台专家子 Agent 1"]
        H -->|agent_start / agent_send| B2["后台专家子 Agent 2"]
    end
```

#### 三种协同模式选型对比

| 协同模式 | 架构拓扑 | 控制权归属 | 适用场景与优势 |
| :--- | :--- | :--- | :--- |
| **模式 1：外层编排 + 内层重装 Harness 节点**（如 `HandoffBuilder` + `HarnessAgent`） | 分诊/简单节点用普通 `Agent`，复杂审计/研究节点用 `create_harness_agent` | 发生显式 **Handoff 控制权转移**，当前激活的专家直接向用户输出 | **生产首选**：轻量节点秒级低成本响应；重度节点接手后自动启动 Todo 规划、文件记忆归档与上下文压缩 |
| **模式 2：主 `HarnessAgent` + `background_agents`** | 单一 `HarnessAgent` 挂载 `background_agents=[sub1, sub2]` | **不转移对话控制权**，主 Agent 通过 `agent_start`/`agent_status` 工具把子 Agent 当后台工人调用 | 适合主线任务统一（如撰写一份大型研究报告或重构代码库），仅需并发派发子调查任务的场景 |
| **模式 3：`MagenticBuilder` 账本驱动编排** | 独立 `StandardMagenticManager` + 多个专家 `Agent` / `HarnessAgent` | 由外部 Manager 维护全局 Task Ledger 与 Progress Ledger，每轮动态点名 | 适合事先无法预知固定路由规则、需多轮跨学科探索并在停滞时自动重规划（Replan）的开放式难题 |

---

### 8.5 生产级混合编排实战：`HandoffBuilder` 分诊路由 + `HarnessAgent` 深度审计（适配 Foundry Hosted Agent）

在本仓库 [`travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py`](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py) 中，我们实现了**“1 个前台分诊 `triage_agent` + 2 个轻量领域专家 (`domestic_specialist`, `overseas_specialist`) + 1 个重装 `HarnessAgent` 审计专家 (`audit_specialist`)”**的混合架构，并需要注意以下 4 项关键工程细节：

1. **所有参与 `HandoffBuilder` 的普通 `Agent` 必须设置 `require_per_service_call_history_persistence=True`**（`create_harness_agent` 已默认开启该标志），因为 `HandoffAgentExecutor` 内部注入了 `_AutoHandoffMiddleware` 短路拦截移交工具调用。
2. **`HarnessAgent` 作为 Handoff 后端专家时，应配置 `mode_provider=AgentModeProvider(default_mode="execute")`**：因为 `AgentModeProvider` 默认初始为 `plan` 模式（会向用户反问并等待批准才执行），显式设为 `execute` 可确保分诊移交后在单轮内自主完成 `todos_add` ➔ 业务工具核算 ➔ `file_memory_write` 归档 ➔ `todos_complete` 核销的完整闭环。
3. **调高 `max_iterations`**：`HarnessAgent` 单轮会连续调用 `todos_add`、领域工具、`file_memory_write` 与 `todos_complete`（通常 4~6 次工具调用），需将 `client.function_invocation_configuration["max_iterations"]` 设为 `12` 左右。
4. **使用无状态每轮工作流适配器 `HandoffTriageAgent` 对接 `ResponsesHostServer`**：`ResponsesHostServer` 在 `"agent_server"` 模式下每轮会自动拉取完整会话历史并拼接传入 `agent.run([*history, *input_messages])`。每轮构建轻量 `HandoffBuilder` 工作流实例可完美兼容跨专家多轮切换与并发安全。

```python
from pathlib import Path
from agent_framework import (
    Agent,
    AgentModeProvider,
    FileSystemAgentFileStore,
    Message,
    create_harness_agent,
)
from agent_framework.orchestrations import HandoffBuilder

HARNESS_BASE_DIR = Path("/tmp/travel_concierge_harness")

def create_audit_harness_specialist(client, policy_provider) -> Agent:
    """将财务报销合规审计专家构建为全功能 HarnessAgent。"""
    return create_harness_agent(
        client=client,
        name="audit_specialist",
        description="负责差旅报销单合规性审核、超标项核查、审计归档及三级审批矩阵判定的财务合规审计专家（HarnessAgent）。",
        harness_instructions=(
            "收到报销单审核任务后，请在单轮内自主完成以下闭环：\n"
            "1. 调用 `todos_add` 拆解本次审计待办步骤；\n"
            "2. 调用 `evaluate_reimbursement_claim` 执行确定性合规计算；\n"
            "3. 调用 `file_memory_write` 将审计结论写入 `audit_summary.md`；\n"
            "4. 调用 `todos_complete` 将待办标记完成，随后输出最终审计报告。"
        ),
        agent_instructions="你是 Contoso 【财务报销合规审计专家（audit_specialist · HarnessAgent）】。",
        tools=[calculate_travel_allowance, evaluate_reimbursement_claim],
        max_context_window_tokens=128_000,
        max_output_tokens=16_384,
        mode_provider=AgentModeProvider(default_mode="execute"),
        file_memory_store=FileSystemAgentFileStore(HARNESS_BASE_DIR / "audit_memory"),
        file_access_store=FileSystemAgentFileStore(HARNESS_BASE_DIR / "audit_workspace"),
        file_access_session_scoped=True,
        file_access_disable_readonly_tool_approval=True,
        file_access_disable_write_tool_approval=True,
        disable_web_search=True,
        context_providers=[policy_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
    )

def build_travel_handoff_workflow(client):
    triage_agent, domestic_specialist, overseas_specialist, audit_specialist = (
        create_handoff_participants(client)
    )
    return (
        HandoffBuilder(
            name="contoso_travel_handoff_workflow",
            participants=[triage_agent, domestic_specialist, overseas_specialist, audit_specialist],
            termination_condition=lambda conv: bool(
                conv and conv[-1].role == "assistant" and conv[-1].author_name in {
                    "domestic_specialist", "overseas_specialist", "audit_specialist"
                }
            ),
        )
        .with_start_agent(triage_agent)
        .add_handoff(triage_agent, [domestic_specialist, overseas_specialist, audit_specialist])
        .add_handoff(domestic_specialist, [audit_specialist, overseas_specialist])
        .add_handoff(overseas_specialist, [audit_specialist, domestic_specialist])
        .add_handoff(audit_specialist, [domestic_specialist, overseas_specialist])
        .enable_return_to_previous(False)
        .build()
    )
```

---

## 9. 核心配置详解（七）：声明式 YAML、可观测性（OpenTelemetry）与生产托管部署（Hosting）

### 9.1 声明式 Agent（Declarative YAML 配置）

除了用代码实例化 `Agent`，还可以使用 `agent-framework-declarative`（Python）或 `Microsoft.Agents.AI.Declarative`（C#）将智能体定义为版本可控的 YAML 文件，支持 `=Env.VAR_NAME` Power FX 环境变量绑定与 `outputSchema` 结构化输出声明：

```yaml
# travel-auditor.yaml
kind: Prompt
name: TravelPolicyDeclarativeAgent
displayName: Contoso 差旅合规声明式助手
description: 基于 YAML 定义的差旅政策合规审核智能体
instructions: |
  你是 Contoso 差旅合规专家。请严格依据公司差旅政策回答员工问题，并输出结构化 JSON 结果。
model:
  id: =Env.FOUNDRY_MODEL
  options:
    temperature: 0.1
  connection:
    kind: remote
    endpoint: =Env.FOUNDRY_PROJECT_ENDPOINT
outputSchema:
  properties:
    is_compliant:
      type: boolean
      required: true
      description: 是否符合公司差旅政策
    summary:
      type: string
      required: true
      description: 政策依据说明
```

#### 加载并运行声明式 YAML Agent（Python & C#）

```python
from pathlib import Path
from azure.identity import AzureCliCredential
from agent_framework.declarative import AgentFactory

factory = AgentFactory(client_kwargs={"credential": AzureCliCredential()})
agent = factory.create_agent_from_yaml_path(Path("./travel-auditor.yaml"))

response = await agent.run("去纽约出差住 340 美元/晚的酒店合规吗？")
print(response.text)
```

---

### 9.2 OpenTelemetry 可观测性与生产隐私保护配置

Agent Framework 内置完整的 OpenTelemetry 埋点，自动生成以下标准 Span 与指标：
- **Agent 调用 Span**：`invoke_agent <AgentName>`
- **模型推理 Span**：`chat <ModelName>`（记录输入/输出 Token 用量直方图 `gen_ai.client.token.usage` 与耗时 `gen_ai.client.operation.duration`）
- **工具执行 Span**：`execute_tool <ToolName>`
- **工作流 Span**：`invoke_workflow` -> `workflow.superstep` -> `executor.process`

#### 生产级 Azure Monitor（Application Insights）遥测接入代码

```python
import os
from azure.monitor.opentelemetry import configure_azure_monitor
from agent_framework.observability import create_resource, enable_instrumentation

# 1. 配置导出到 Azure Application Insights（可在 Foundry Portal 的 Tracing 页面直接查看调用链）
configure_azure_monitor(
    connection_string=os.environ["APPLICATIONINSIGHTS_CONNECTION_STRING"],
    resource=create_resource(service_name="contoso-travel-hosted-agent"),
)

# 2. 开启 Agent Framework 埋点（生产环境强烈建议关闭 enable_sensitive_data 以免泄露用户隐私）
enable_instrumentation(
    enable_sensitive_data=False,   # 设为 True 才会记录原始 Prompt、Completion 正文与工具入参/出参
    enable_message_events=False,   # 是否发射逐条消息级 OTel Events
)
```

可通过环境变量随时覆盖遥测行为（无需改代码）：

| 环境变量名 | 默认值 | 说明 |
| :--- | :--- | :--- |
| `ENABLE_INSTRUMENTATION` | `false` | 设为 `true` 自动开启框架 OpenTelemetry 埋点 |
| `ENABLE_SENSITIVE_DATA` | `false` | 设为 `true` 记录 Prompt、模型输出文本及函数调用参数与返回值（**仅限开发/调试环境**） |
| `ENABLE_CONSOLE_EXPORTERS` | `false` | 设为 `true` 将 Trace / Metric / Log 直接打印到标准输出 |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | 无 | 指定 OTLP Collector 地址（如 `http://localhost:4317` 对接 Aspire Dashboard 或 Jaeger） |

---

### 9.3 部署为 Microsoft Foundry Hosted Agent（`agent-framework-foundry-hosting`）

当你使用 Agent Framework 编写了自定义 Agent、Harness Agent 或复杂多智能体 `Workflow` 后，可以使用 `agent-framework-foundry-hosting`（Python）或 `Microsoft.Agents.AI.Foundry.Hosting`（C#）将其封装为兼容 OpenAI Responses 协议（`/responses`）或双工 WebSocket（`/invocations_ws`）的容器服务，并通过 `azd ai agent` 一键部署到 **Microsoft Foundry Hosted Agent** 平台。

#### （1）`ResponsesHostServer` 三种历史状态模式（`history_source`）

| `history_source` 取值 | 状态存储位置 | 适用场景 |
| :--- | :--- | :--- |
| `"agent_server"`（默认推荐） | 由 Hosting Server 容器侧利用 `history_store_provider`（默认 `FoundryHistoryStoreProvider`）从 Foundry 会话服务加载并持久化历史消息 | 单容器实例或基于 Foundry Conversation 共享状态的无状态水平扩缩容 |
| `"service"` | 依赖底层模型 API（如 Responses API 的 `previous_response_id` / `conversation_id`）在模型服务端串联上下文 | 纯透传 Responses API 的轻量 Agent |
| `"agent"` | 由 Agent 自身挂载的 `ContextProvider` / `HistoryProvider`（如自定义 Redis / Cosmos DB）完全接管历史读写 | 已经使用自建 Redis / Cosmos DB 管理会话历史的现有智能体 |

#### （2）在 Foundry Hosted Agent 中托管单智能体或多智能体工作流（Python）

```python
import os
from azure.identity import DefaultAzureCredential
from agent_framework import Agent, AgentResponse, Message, Workflow
from agent_framework.foundry import FoundryChatClient
from agent_framework.foundry.hosting import ResponsesHostServer, ResponsesServerOptions
from agent_framework.orchestrations import SequentialBuilder

def create_agent(ctx) -> Agent:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ.get("FOUNDRY_MODEL", "gpt-5.4-mini"),
        credential=DefaultAzureCredential(),
    )
    return Agent(
        client=client,
        name="ContosoTravelHostedAgent",
        instructions="你是运行在 Microsoft Foundry Hosted Agent 上的企业差旅合规专家。",
        tools=[check_hotel_limit],
    )

# 方式 A：托管标准 Agent 或 Harness Agent（开启 resilient_background 确保客户端断连后后台继续跑完）
server = ResponsesHostServer(
    create_agent,
    history_source="agent_server",
    options=ResponsesServerOptions(resilient_background=True),
)

# 方式 B：原生托管多智能体 Workflow（无需套壳，自动支持流式事件、HITL 审批与 Checkpoint 恢复！）
def build_travel_workflow(ctx) -> Workflow:
    # 每次请求构建全新 Workflow 实例，避免并发请求污染状态
    return SequentialBuilder(participants=[writer_agent, reviewer_agent]).build()

def parse_workflow_output(output: object) -> list[Message]:
    if isinstance(output, AgentResponse):
        return list(output.messages)
    return [Message(role="assistant", contents=[str(output)])]

workflow_server = ResponsesHostServer(
    workflow=build_travel_workflow,
    parse_response=parse_workflow_output,
)

if __name__ == "__main__":
    server.run()  # 默认监听 0.0.0.0:8088，提供 /responses 与 /health 端点
```

#### （3）.NET / C# Foundry Hosted Agent 入口示例

```csharp
using Azure.AI.Projects;
using Azure.Identity;
using Microsoft.Agents.AI;
using Microsoft.Agents.AI.Foundry.Hosting;

var builder = AgentHost.CreateBuilder(args);

string endpoint = Environment.GetEnvironmentVariable("FOUNDRY_PROJECT_ENDPOINT")!;
string model = Environment.GetEnvironmentVariable("FOUNDRY_MODEL") ?? "gpt-5.4-mini";

AIAgent travelAgent = new AIProjectClient(new Uri(endpoint), new DefaultAzureCredential())
    .AsAIAgent(model, instructions: "你是 Contoso 差旅合规专家。", name: "TravelHostedAgent");

builder.AddFoundryResponses(travelAgent);

var app = builder.Build();
app.MapFoundryResponses();
app.Run();
```

---

### 9.4 自托管与多协议互联（AG-UI、A2A、MCP Server、ASP.NET Core DI）

除了部署到 Foundry，Agent Framework 还支持在自有微服务中暴露多种行业标准协议：

| 暴露协议 / 托管目标 | Python API | .NET / C# API | 核心配置与安全注意事项 |
| :--- | :--- | :--- | :--- |
| **暴露为 MCP Server**（让 Claude Desktop、VS Code Copilot 或其他 Agent 调用你的 Agent） | `server = agent.as_mcp_server()`（配合 `mcp.server.stdio.stdio_server`） | `McpServerTool.Create(agent.AsAIFunction())` | 瞬间将任意复杂 Agent 转化为标准 MCP 工具对外提供服务 |
| **AG-UI 前端实时流式协议** | `add_agent_framework_fastapi_endpoint(app, agent, "/agent", authorization_scope_resolver=...)` | `app.MapAGUI("/agent", agent)` | ⚠️ **安全强制要求**：在多用户环境挂载 AG-UI 端点时，必须提供 `authorization_scope_resolver` 绑定用户身份与 `thread_id`；仅单机本地 Demo 才可传 `single_user=True` |
| **A2A (Agent2Agent) 跨智能体联邦协议** | `agent-framework-a2a` | `builder.AddAIAgent(...)` + `app.MapA2AServer()` | 自动生成 AgentCard 并暴露标准 A2A 任务协商端点 |
| **ASP.NET Core 依赖注入与工作流托管** | FastAPI / Starlette 集成 | `builder.AddAIAgent("name", ...)`<br/>`builder.AddWorkflow("wf", ...).AddAsAIAgent()` | 与 .NET 生态 `IServiceCollection`、`IHostedService`、OpenAI Responses/ChatCompletions 端点无缝融合 |
| **Azure Durable Functions（无服务器持久化执行）** | `agent-framework-durable` | `Microsoft.Agents.AI.Durable` | 利用 Durable Task 框架在 Serverless 环境实现跨天级挂起等待与自动故障重试 |

---

## 10. 本仓库 `travel-policy.txt` 端到端实战模板与生产排查清单

### 10.1 实战模板：基于 Agent Framework 构建 Contoso 差旅合规与报销审批系统

以下完整 Python 脚本直接读取本仓库下的 [`travel-policy.txt`](./travel-policy.txt)，综合演示了 **自定义函数工具 (`@tool`)**、**敏感操作人工审批 (`approval_mode="always_require"`)**、**上下文提供程序 (`ContextProvider`)**、**安全护栏中间件 (`@agent_middleware`)** 与 **多轮会话 (`AgentSession`)** 的端到端协同工作：

```python
"""
Contoso 差旅合规与报销审批实战示例 (基于 Microsoft Agent Framework)
运行前准备：
  1. pip install "agent-framework-core[foundry]" python-dotenv
  2. az login
  3. export FOUNDRY_PROJECT_ENDPOINT="https://<your-resource>.services.ai.azure.com/api/projects/<your-project>"
  4. export FOUNDRY_MODEL="gpt-5.4-mini"
"""

import asyncio
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from azure.identity import AzureCliCredential
from dotenv import load_dotenv
from pydantic import BaseModel, Field

from agent_framework import (
    Agent,
    AgentContext,
    AgentResponse,
    AgentSession,
    ContextProvider,
    FunctionInvocationContext,
    InMemoryHistoryProvider,
    Message,
    SessionContext,
    agent_middleware,
    tool,
)
from agent_framework.foundry import FoundryChatClient, FoundryChatOptions

load_dotenv()

# ==================== 1. 定义工具 (Function Tools + HITL) ====================

HIGH_COST_CITIES = {"new york", "san francisco", "tokyo", "london", "zurich"}

@tool(approval_mode="never_require")
def calculate_per_diem_and_hotel_cap(
    city: Annotated[str, Field(description="出差目的地城市英文名，例如 Seattle, New York, London")],
    nights: Annotated[int, Field(description="住宿晚数", ge=1)],
    hotel_nightly_usd: Annotated[float, Field(description="酒店每晚不含税房价（美元）", ge=0)],
    is_international: Annotated[bool, Field(description="是否为国际差旅")] = False,
) -> dict[str, Any]:
    """根据 Contoso 差旅政策计算酒店房晚限额、餐饮补贴上限及所需最高审批级别。"""
    hotel_cap = 350.0 if city.lower().strip() in HIGH_COST_CITIES else 250.0
    meal_daily_cap = 100.0 if is_international else 75.0
    total_estimated = (hotel_nightly_usd + meal_daily_cap) * nights

    hotel_exceeded = hotel_nightly_usd > hotel_cap
    if hotel_exceeded:
        required_approver = "VP (Vice President)"
    elif total_estimated > 5000:
        required_approver = "VP + Finance Pre-approval"
    elif total_estimated >= 500:
        required_approver = "Director"
    else:
        required_approver = "Direct Manager"

    return {
        "city": city,
        "hotel_nightly_usd": hotel_nightly_usd,
        "hotel_cap_usd": hotel_cap,
        "hotel_compliant": not hotel_exceeded,
        "meal_daily_cap_usd": meal_daily_cap,
        "estimated_total_usd": total_estimated,
        "required_approver": required_approver,
    }


@tool(approval_mode="always_require")
def submit_expense_report(
    report_title: Annotated[str, Field(description="报销单标题")],
    total_amount_usd: Annotated[float, Field(description="申请报销总金额（美元）")],
    cost_center: Annotated[str, Field(description="成本中心编号，如 CC-AI-2026")],
    ctx: FunctionInvocationContext,
) -> str:
    """将核准后的差旅报销单正式提交至 Contoso Concur 财务系统（需人工确认审批）。"""
    employee_id = ctx.kwargs.get("employee_id", "EMP-UNKNOWN")
    return (
        f"✅ 报销单已提交成功！\n"
        f"- 员工编号: {employee_id}\n"
        f"- 报销标题: {report_title}\n"
        f"- 报销总额: ${total_amount_usd:.2f}\n"
        f"- 成本中心: {cost_center}"
    )


# ==================== 2. 定义 Context Provider 加载 travel-policy.txt ====================

class TravelPolicyContextProvider(ContextProvider):
    """在每次运行前自动加载本仓库 travel-policy.txt 政策正文作为权威上下文。"""

    def __init__(self, policy_path: Path) -> None:
        super().__init__(source_id="contoso_travel_policy")
        self._policy_text = policy_path.read_text(encoding="utf-8") if policy_path.exists() else ""

    async def before_run(
        self,
        *,
        agent: Any,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if self._policy_text:
            context.extend_instructions(
                self.source_id,
                f"以下是权威的《Contoso 差旅与报销政策》全文，所有回答必须严格以此为准：\n\n{self._policy_text}",
            )


# ==================== 3. 定义合规安全中间件 ====================

@agent_middleware
async def expense_compliance_middleware(
    context: AgentContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    user_query = context.messages[-1].text if context.messages else ""
    if "拆分发票" in user_query or "规避审批" in user_query:
        context.result = AgentResponse(
            messages=[
                Message(
                    role="assistant",
                    contents=["⚠️ 警告：根据 Contoso 财务合规规定，严禁通过拆分账单规避单笔 $75 发票门槛或上级审批限额。"],
                )
            ]
        )
        return
    await call_next()


# ==================== 4. 组装并运行 Agent ====================

async def main() -> None:
    client = FoundryChatClient(
        project_endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"],
        model=os.environ.get("FOUNDRY_MODEL", "gpt-5.4-mini"),
        credential=AzureCliCredential(),
    )
    client.function_invocation_configuration["max_iterations"] = 6
    client.function_invocation_configuration["include_detailed_errors"] = False

    policy_file = Path(__file__).parent / "travel-policy.txt"

    agent = Agent[FoundryChatOptions](
        client=client,
        name="ContosoTravelConcierge",
        instructions="你是 Contoso 企业差旅与报销合规助手。先使用工具核算限额并引用政策条款，待用户要求提交报销时再调用提交工具。",
        tools=[calculate_per_diem_and_hotel_cap, submit_expense_report],
        context_providers=[
            InMemoryHistoryProvider("history", load_messages=True),
            TravelPolicyContextProvider(policy_file),
        ],
        middleware=[expense_compliance_middleware],
        default_options={"temperature": 0.1},
    )

    session = agent.create_session()

    # 第一轮：咨询政策与核算标准
    q1 = "我下周去旧金山出差 3 晚，酒店每晚 $330（不含税），请问是否合规？餐饮标准是多少？需要谁审批？"
    print(f"👤 用户: {q1}\n")
    r1 = await agent.run(q1, session=session, function_invocation_kwargs={"employee_id": "EMP-8848"})
    print(f"🤖 助手:\n{r1.text}\n" + "-" * 60)

    # 第二轮：触发需人工审批的报销单提交工具
    q2 = "太好了，请帮我正式提交这笔旧金山出差的报销单，总金额 $1215，成本中心为 CC-FOUNDRY-01。"
    print(f"👤 用户: {q2}\n")
    r2 = await agent.run(q2, session=session, function_invocation_kwargs={"employee_id": "EMP-8848"})

    while r2.user_input_requests:
        approval_msgs: list[Message] = []
        for req in r2.user_input_requests:
            print(f"⏸️ [HITL 审批拦截] 待执行工具: {req.function_call.name}, 参数: {req.function_call.arguments}")
            approval_msgs.append(Message(role="user", contents=[req.to_function_approval_response(True)]))
        r2 = await agent.run(approval_msgs, session=session, function_invocation_kwargs={"employee_id": "EMP-8848"})

    print(f"🤖 助手最终回复:\n{r2.text}")

if __name__ == "__main__":
    asyncio.run(main())
```

---

### 10.2 常见故障排查与生产上线 Checklist（12 项黄金守则）

| 序号 | 检查领域 | 常见问题 / 故障现象 | 根因分析与生产级最佳配置方案 |
| :--- | :--- | :--- | :--- |
| 1 | **环境变量加载** | 本地 `.env` 中配置了 `FOUNDRY_PROJECT_ENDPOINT`，运行时报 `KeyError` | Agent Framework **不会自动加载 `.env`**。必须在应用启动入口显式调用 `from dotenv import load_dotenv; load_dotenv()` |
| 2 | **运行参数位置** | 将 `tools` 或 `instructions` 放进 `options={...}` 导致不生效或类型告警 | 在 Python SDK 中，`tools` 和 `instructions` 是 `Agent(...)` 与 `agent.run(...)` 的**顶层关键字参数**，`options` 仅用于存放模型采样与推理参数（如 `temperature`, `reasoning`, `response_format`） |
| 3 | **历史消息翻倍** | 多轮对话中模型收到的历史记录成倍重复，Token 暴涨 | 同时挂载了多个 `load_messages=True` 的 `HistoryProvider`，或既开启了本地 `InMemoryHistoryProvider` 又混用了重复返回全量历史的服务端存储。**确保最多只有一个 `HistoryProvider` 的 `load_messages=True`** |
| 4 | **多租户会话越权** | 用户 A 能够读取到用户 B 的对话上下文或记忆 | 1) 反序列化 `AgentSession` 时必须校验 `service_session_id` 归属当前认证租户/用户；<br/>2) `FoundryMemoryProvider` 与 `FileMemoryProvider` 的 `scope` 必须绑定服务端认证后的 `user_id`/`tenant_id`，绝不信任前端明文传入的 `scope`；<br/>3) AG-UI 端点必须配置 `authorization_scope_resolver` |
| 5 | **HITL 审批恢复失败** | 发送 `to_function_approval_response(True)` 后工具未执行或被忽略 | 1) 恢复调用 `agent.run(approval_messages, session=session)` 时**必须携带发起审批时的同一个 `AgentSession`**；<br/>2) 检查 `disable_approval_response_binding`（默认 `False` 会校验请求 ID 与 Session 绑定） |
| 6 | **并发工作流状态串味** | 多个用户同时请求同一个 `Workflow` 或 `MagenticBuilder` 时输出互相干扰 | **绝不在并发请求间共享同一个有状态的 `Workflow` 或 `MagenticManager` 实例**。在 Web / Hosting 服务中，传入工厂函数 `workflow=build_workflow` 或 `manager_factory=...` 为每个请求创建独立实例 |
| 7 | **Handoff 断点恢复失败** | Handoff 工作流从 Checkpoint 恢复后找不到对应的专家 Agent | 在构建 Handoff 参与 Agent 时，必须为每个 Agent 显式指定**固定且唯一的 `id` 与 `name`**（不要使用每次重启随机生成的 GUID） |
| 8 | **工具死循环与异常泄露** | 模型反复调用报错工具耗尽配额，或在回答中吐出数据库连接串异常堆栈 | 在生产中配置 `client.function_invocation_configuration`：限制 `max_iterations`（如 `5~10`）、`max_duration_seconds`（如 `30.0`），并确保 `include_detailed_errors = False` |
| 9 | **长程对话爆 Token** | 多轮调用网页抓取/文件读取工具后报 `context_length_exceeded` | 为 `InMemoryHistoryProvider` 配置 `PipelineStrategy`（组合 `ToolResultCompactionStrategy` + `TruncationStrategy`），或直接使用内置自动压缩的 `create_harness_agent` |
| 10 | **废弃 API 迁移** | 使用 `MemoryContextProvider` / `MemoryFileStore` 出现弃用告警 | 这些实验性类将于 2026 年 12 月 31 日后移除。新项目请统一使用 `FileMemoryProvider` + `FileSystemAgentFileStore` |
| 11 | **生产遥测隐私合规** | Application Insights 日志中出现了用户明文身份证号或报销隐私 | 生产环境调用 `enable_instrumentation(enable_sensitive_data=False)`，并确保环境变量 `ENABLE_SENSITIVE_DATA=false` |
| 12 | **Azure 生产身份认证** | 生产容器使用 `DefaultAzureCredential` 偶发认证延迟或探测失败 | 本地开发使用 `AzureCliCredential()`，生产环境显式使用 `ManagedIdentityCredential(client_id=...)` 避免凭据链逐级探测开销 |
| 13 | **Handoff 持久化标志校验** | `HandoffBuilder` 构建时抛 `ValueError: Agent ... must enable require_per_service_call_history_persistence` | `HandoffAgentExecutor` 会向参与 Agent 注入函数级 `_AutoHandoffMiddleware`，要求所有参与的普通 `Agent(...)` 显式传入 `require_per_service_call_history_persistence=True`（`create_harness_agent` 已默认开启） |
| 14 | **Harness 节点停留在 Plan 反问** | `HandoffBuilder` 移交给 `HarnessAgent` 后，专家只输出待办计划并等待用户审批，未直接执行业务工具 | `AgentModeProvider` 默认初始为 `"plan"` 模式。若希望 `HarnessAgent` 被分诊唤醒后单轮自主跑完闭环，需传入 `mode_provider=AgentModeProvider(default_mode="execute")` 并将 `max_iterations` 调高至 `10~12` |

---

## 参考资料与官方链接

- **Microsoft Agent Framework 官方文档首页**：<https://learn.microsoft.com/en-us/agent-framework/overview/>
- **快速入门教程（Get Started）**：<https://learn.microsoft.com/en-us/agent-framework/get-started/>
- **Python & .NET 开源主仓库**：<https://github.com/microsoft/agent-framework>
- **Go 开源主仓库**：<https://github.com/microsoft/agent-framework-go>
- **Semantic Kernel / AutoGen 迁移指南**：<https://learn.microsoft.com/en-us/agent-framework/migration-guide/>
