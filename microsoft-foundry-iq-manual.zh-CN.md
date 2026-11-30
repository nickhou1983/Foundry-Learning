# Microsoft Foundry IQ（Azure AI Search）快速入门与详细功能操作演示手册

> **适用版本**：Foundry IQ（Azure AI Search）REST API `2026-10-01`（GA）与 `2026-11-01-preview`（Preview）｜ `azure-search-documents` Python SDK ｜ `azure-ai-projects >= 2.0.0`  
> **配套文档**：[Microsoft Foundry Agent 快速入门手册](./microsoft-foundry-agent-quickstart.zh-CN.md) ｜ [Microsoft Foundry Agent 核心功能使用手册](./microsoft-foundry-agent-manual.zh-CN.md) ｜ [Microsoft Foundry Copilot Harness 深度指导手册](./microsoft-foundry-copilot-harness-manual.zh-CN.md) ｜ [示例差旅制度 `travel-policy.txt`](./travel-policy.txt)  
> **安全约定**：本手册所有演示代码均遵循零硬编码密钥规范，默认采用 `DefaultAzureCredential` 与托管身份（Managed Identity）；若临时使用环境变量注入凭据，仅在当前终端会话一次性 `export`，绝不写入代码或配置文件。

---

## 目录

1. [核心架构与全景选型 (`#architecture`)](#architecture)
2. [前置条件与零密钥 RBAC 权限矩阵 (`#prereq-rbac`)](#prereq-rbac)
3. [快速入门（Quickstart）：15 分钟跑通双路线 (`#quickstart`)](#quickstart)
4. [功能操作演示一：知识源（Knowledge Sources）全场景配置 (`#knowledge-sources`)](#knowledge-sources)
5. [功能操作演示二：推理深度（Reasoning Effort）、输出模式与流式调优 (`#retrieval-tuning`)](#retrieval-tuning)
6. [功能操作演示三：Foundry Agent MCP 接入与文档级 ACL 权限隔离 (`#agent-mcp-acl`)](#agent-mcp-acl)
7. [生产级验收矩阵、Activity 诊断排障与资源清理 (`#validation-troubleshooting`)](#validation-troubleshooting)

---

<a id="architecture"></a>
## 1. 核心架构与全景选型 (`#architecture`)

### 1.1 什么是 Foundry IQ？双层 API 能力演进

**Foundry IQ** 是 **Azure AI Search** 在智能体时代的演进形态。它在保留底层高吞吐索引与查询引擎（**Classic Search，经典搜索**）的同时，新增了专为多轮对话与多智能体协作设计的顶层知识编排层（**Agentic Retrieval，智能体检索**）：

| 对比维度 | **Classic Search（经典搜索 API）** | **Agentic Retrieval（智能体检索 / 知识库 API）** |
| :--- | :--- | :--- |
| **核心抽象对象** | 单一 `Search Index`（搭配 `Indexer`、`Skillset`、`Data Source`） | 顶层 `Knowledge Base（知识库）` + 多个 `Knowledge Source（知识源）` |
| **数据接入模式** | 必须先将数据推送（Push）或拉取（Pull）到 JSON 索引中 | 支持**索引型知识源**（自动生成摄取管线）与**远程型知识源**（查询时实时调 API，免落盘） |
| **查询规划能力** | 无规划，客户端构造单次查询请求直接检索单一索引 | 内置 **LLM 查询规划器**，结合多轮对话历史将复杂问题拆解为多条并行子查询（Subqueries） |
| **排序与迭代机制** | 倒排索引 BM25 + 向量检索 + L2 语义重排（Semantic Ranker） | 各子查询独立混合检索与 L2 语义重排 + **L3 语义分类器**（`medium` 模式下结果不足自动触发二次迭代检索） |
| **返回响应结构** | 扁平的文档匹配列表（按 Schema 字段返回） | **三元组响应**：`response`（抽取式片段或 LLM 合成答案）+ `references`（带 `docKey`/`citationUrl` 的引用）+ `activity`（全链路执行与 Token 审计日志） |
| **Agent 接入方式** | 需开发者自行编写检索代码或封装自定义工具 | 每个知识库原生暴露标准 **MCP 端点**（`knowledge_base_retrieve` 工具），支持 Foundry Agent 与 Copilot Studio 一键挂载 |

### 1.2 微软三大 IQ 协同矩阵

在企业级智能体架构中，Foundry IQ、Fabric IQ 与 Work IQ 分别负责不同维度的组织智能，且 Foundry IQ 可将另外两者作为远程知识源统一聚合：

| IQ 工作负载 | 核心职责 | 典型数据源 | 在 Foundry IQ 中的协同方式 |
| :--- | :--- | :--- | :--- |
| **Foundry IQ** | 跨源结构化/非结构化知识检索与权限感知 Grounding | Azure Blob、ADLS Gen2、Azure SQL、SharePoint、OneLake、本地文件、公共 Web | 作为统一的 `Knowledge Base` 编排底座向 Agent 暴露 MCP 接口 |
| **Fabric IQ** | 商业数据分析与语义智能层 | Microsoft Fabric 中的业务本体（Ontology）、语义模型、图谱与 Data Agent | 通过 `fabricDataAgent` 或 `fabricOntology` 远程知识源接入 Foundry IQ |
| **Work IQ** | M365 组织协作与工作上下文智能层 | 邮件、会议记录、Teams 聊天、文档协作信号与工作流脉络 | 通过 `workIq` 远程知识源接入 Foundry IQ |

### 1.3 Agentic Retrieval 端到端检索管线

```mermaid
sequenceDiagram
    autonumber
    participant User as 终端用户 / 调用方
    participant Agent as Foundry Agent (MCP Client)
    participant KB as Foundry IQ Knowledge Base
    participant LLM as 规划与合成模型 (Azure OpenAI / Retriever 1)
    participant IdxKS as 索引型知识源 (Blob / SQL / Index / OneLake)
    participant RemKS as 远程型知识源 (SharePoint / Fabric / Work IQ / Web)

    User->>Agent: 提问复合问题（含多轮上下文 + 用户 Entra Token）
    Agent->>KB: 调用 MCP 工具 `knowledge_base_retrieve`<br/>透传 `x-ms-query-source-authorization`
    alt reasoningEffort = low / medium / auto
        KB->>LLM: 1. 查询规划（Query Planning）：结合历史改写并拆解子查询、选择目标知识源
        LLM-->>KB: 返回子查询列表 (Subqueries) 与目标源路由
    else reasoningEffort = minimal (默认免模型)
        KB->>KB: 跳过 LLM 规划，直接向所有候选知识源派发语义意图
    end

    par 2. 跨源并行检索 + 检索层权限裁剪 (Security Trimming)
        KB->>IdxKS: 并行执行混合检索 (BM25 + Vector) + ACL 过滤 + L2 语义重排
        IdxKS-->>KB: 返回高分文档块 + Citation URL
    and
        KB->>RemKS: 携带用户身份实时调用远程 API + L2 语义重排
        RemKS-->>KB: 返回实时受控片段 / Web 摘要
    end

    opt reasoningEffort = medium 且首轮上下文不足
        KB->>LLM: 3. L3 语义分类器评估（判定信息是否充足）
        LLM-->>KB: 触发第 2 轮补充子查询（最多重试 1 次）
        KB->>IdxKS: 执行补充检索并合并 L3 重打分 (0.0 ~ 4.0)
    end

    alt outputMode = answerSynthesis
        KB->>LLM: 4. 基于保留片段生成带 [ref_id] 引用的自然语言回答
        LLM-->>KB: 返回合成答案
    else outputMode = extractiveData
        KB->>KB: 4. 直接组装高相关性原文片段
    end

    KB-->>Agent: 返回 { response, references, activity }
    Agent-->>User: 输出带溯源标注的最终回答
```

### 1.4 REST API 与 SDK 版本契约选型

在编写代码或 REST 请求前，请先确认目标特性对应的 API 版本契约：

| API 版本 | 状态 | 支持的核心能力边界 |
| :--- | :--- | :--- |
| **`2026-10-01`** | **GA（正式版）** | `minimal` / `low` / `medium` 推理深度、LLM 查询规划与答案合成（`answerSynthesis`）、原文引用（Citations）、SSE 流式输出（`Accept: text/event-stream`）、按请求知识源参数控制与限额、Blob/ADLS/Indexed SharePoint 原生权限摄取 |
| **`2026-11-01-preview`** | **Public Preview** | 包含 GA 全部能力，并新增：`auto` 自动推理深度、**Microsoft Retriever 1** 专属规划模型、知识库 **MCP 端点**（`/knowledgebases/{name}/mcp`）、`resultsProcessing: "none"` 绕过重排、图像传入答案合成（`enableImageServing`）、异步文件直传、Topic Graph 向量增强、Remote SharePoint / Fabric / Work IQ / MCP 远程知识源 |
| **`2026-04-01`** | 旧版稳定契约 | 仅支持 `intents` 输入、`minimal` 免模型规划与 `extractiveData` 抽取式输出 |

---

<a id="prereq-rbac"></a>
## 2. 前置条件与零密钥 RBAC 权限矩阵 (`#prereq-rbac`)

### 2.1 资源与模型准备清单

1. **Foundry IQ（Azure AI Search）服务**：
   - 建议使用 **Basic（基本）或更高层级**（支持系统分配的托管身份与完整语义重排；若需配置私有网络 Shared Private Link 则需 `S2`、`S3`、`L1` 或 `L2` 层级）。
   - 若需使用 `medium` 推理深度，Search 服务需位于支持区域（如 `eastus`、`eastus2`、`westus2`、`westus3`、`swedencentral`、`northEurope`、`uksouth`、`japaneast`、`southeastasia` 等）。
2. **Microsoft Foundry 项目与模型部署**：
   - **嵌入模型（Embedding Model）**：如 `text-embedding-3-large`（维度 3072）或 `text-embedding-3-small`（维度 1536），用于索引自动向量化与查询向量转换。
   - **聊天/规划模型（Chat Completion Model）**：如 `gpt-4.1-mini`、`gpt-4o-mini`、`gpt-5-mini` 或 `gpt-5`，用于查询规划（Query Planning）、Web 摘要与答案合成（Answer Synthesis）。
3. **本地开发环境**：
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --pre "azure-search-documents>=11.7.0b2" "azure-ai-projects>=2.0.0" azure-identity requests
   ```

### 2.2 全链路 RBAC 角色授权矩阵

Foundry IQ 涉及四个身份主体之间的跨资源调用，生产环境强烈建议启用 **基于角色的访问控制（RBAC）** 并开启各资源的系统托管身份（System-assigned Managed Identity）：

| 授权主体（Who） | 目标资源作用域（Where） | 必配 RBAC 角色（Role） | 用途说明 |
| :--- | :--- | :--- | :--- |
| **开发者本人账号** | Foundry IQ（Search 服务） | `Search Service Contributor`<br/>`Search Index Data Contributor`<br/>`Search Index Data Reader` | 创建/管理知识源与知识库、上传索引数据、执行检索测试 |
| **开发者本人账号** | Microsoft Foundry 资源 / 项目 | `Foundry Project Manager`（原 Azure AI Project Manager）<br/>`Foundry User`（原 Azure AI User） | 创建项目 `RemoteTool` 连接、部署模型、创建并调用 Agent |
| **Foundry IQ 服务托管身份** | Microsoft Foundry 资源 | `Cognitive Services User` &<br/>`Cognitive Services OpenAI User` | 让知识源索引器调用 Embedding/多模态模型，以及让知识库在检索时调用 LLM 执行查询规划与答案合成 |
| **Foundry IQ 服务托管身份** | Azure Blob Storage 账户 | `Storage Blob Data Reader`（若配 Asset Store 则需 `Storage Blob Data Contributor`） | 让 Blob 知识源自动拉取容器内文档并写入提取出的图片资产 |
| **Foundry 项目托管身份** | Foundry IQ（Search 服务） | `Search Index Data Reader` | 让 Foundry Agent 通过 `ProjectManagedIdentity` 连接调用知识库 MCP 端点 |

### 2.3 一键配置托管身份与 RBAC 授权脚本（Azure CLI）

在终端中设置资源变量并执行以下 CLI 命令完成全链路免密授权（请替换占位符为实际资源名称，无需任何 API Key）：

```bash
# 1. 设置基础变量（非敏感资源标识符）
export SUBSCRIPTION_ID="<your-subscription-id>"
export RESOURCE_GROUP="<your-resource-group>"
export SEARCH_SERVICE_NAME="<your-search-service-name>"
export FOUNDRY_ACCOUNT_NAME="<your-foundry-account-name>"
export FOUNDRY_PROJECT_NAME="<your-foundry-project-name>"
export STORAGE_ACCOUNT_NAME="<your-storage-account-name>"

az account set --subscription "$SUBSCRIPTION_ID"

# 2. 开启 Foundry IQ (Search) 的系统托管身份并启用 RBAC 数据平面认证
az search service update \
  --name "$SEARCH_SERVICE_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --identity-type SystemAssigned \
  --auth-options aadOrApiKey \
  --aad-auth-failure-mode http401WithBearerChallenge

export SEARCH_PRINCIPAL_ID=$(az search service show \
  --name "$SEARCH_SERVICE_NAME" \
  --resource-group "$RESOURCE_GROUP" \
  --query "identity.principalId" -o tsv)

# 3. 获取各资源的 ARM Resource ID
export SEARCH_RESOURCE_ID=$(az search service show --name "$SEARCH_SERVICE_NAME" -g "$RESOURCE_GROUP" --query id -o tsv)
export FOUNDRY_RESOURCE_ID=$(az cognitiveservices account show --name "$FOUNDRY_ACCOUNT_NAME" -g "$RESOURCE_GROUP" --query id -o tsv)
export STORAGE_RESOURCE_ID=$(az storage account show --name "$STORAGE_ACCOUNT_NAME" -g "$RESOURCE_GROUP" --query id -o tsv)
export CURRENT_USER_OBJECT_ID=$(az ad signed-in-user show --query id -o tsv)

# 4. 为当前登录开发者授予 Search 管理与数据读写角色
for ROLE in "Search Service Contributor" "Search Index Data Contributor" "Search Index Data Reader"; do
  az role assignment create \
    --assignee-object-id "$CURRENT_USER_OBJECT_ID" \
    --assignee-principal-type User \
    --role "$ROLE" \
    --scope "$SEARCH_RESOURCE_ID"
done

# 5. 为 Foundry IQ 托管身份授予 Foundry 模型调用权限与 Blob 读取权限
for ROLE in "Cognitive Services User" "Cognitive Services OpenAI User"; do
  az role assignment create \
    --assignee-object-id "$SEARCH_PRINCIPAL_ID" \
    --assignee-principal-type ServicePrincipal \
    --role "$ROLE" \
    --scope "$FOUNDRY_RESOURCE_ID"
done

az role assignment create \
  --assignee-object-id "$SEARCH_PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal \
  --role "Storage Blob Data Reader" \
  --scope "$STORAGE_RESOURCE_ID"
```

---

<a id="quickstart"></a>
## 3. 快速入门（Quickstart）：15 分钟跑通双路线 (`#quickstart`)

本节以本工作区的差旅制度场景为例，提供**门户零代码配置**与**Python SDK 全代码构建**两条独立快速入门路线。

### 3.1 路线 A：门户零代码快速入门（Azure Portal + Foundry Portal）

#### 第一步：上传练习制度文档到 Azure Blob 容器
1. 在本地准备两份练习文档（复用工作区的 `travel-policy.txt`，并补充一份含城市住宿标准的 `hotel-standard.txt`）：
   - `travel-policy.txt`：含第 2 条（境内普通差旅餐费 120 元/天、项目特别批准 180 元/天）与第 3 条（行程结束后 30 个自然日内提交报销）。
   - `hotel-standard.txt`：
     ```text
     差旅住宿与交通补充规定（2026版）
     第 1 条：一线城市（北京、上海、广州、深圳）普通员工住宿标准上限为 600 元/晚；二线及以下城市上限为 400 元/晚。
     第 2 条：夜间 22:00 后抵达机场或火车站的员工，可凭行程单实报实销打车费用；其余时段市内交通按每日 80 元包干。
     ```
2. 在 Azure Portal 打开存储账户，进入 **Data storage → Containers**，新建容器 `enterprise-policies` 并上传上述文件。

#### 第二步：创建知识源（Knowledge Source）与知识库（Knowledge Base）
你既可以在 **Azure Portal（Foundry IQ 服务页）** 创建，也可以直接在 **Microsoft Foundry 门户（新）** 创建：

1. 登录 [Microsoft Foundry 门户](https://ai.azure.com/)，打开右上角 **New Foundry** 开关，进入你的项目。
2. 在顶部导航栏选择 **Build**，左侧切换到 **Knowledge（知识）** 标签页：
   - 点击 **Create knowledge base（创建知识库）**，连接你的 Foundry IQ（Azure AI Search）服务。
   - **添加知识源（Add knowledge source）**：
     - 选择类型 **Azure blob (Indexed)**，命名为 `travel-policy-blob-ks`。
     - 选择订阅、存储账户及 `enterprise-policies` 容器。
     - 勾选 **Authenticate using managed identity（使用托管身份认证）** → `System-assigned`。
     - 在 **Enable text vectorization（启用文本向量化）** 下点击 **Add vectorizer**，选择你的 Foundry 项目与 `text-embedding-3-large` 部署，认证方式同样选 `System assigned identity`。
     - 保存知识源后，Foundry IQ 会在后台自动创建并运行 `datasource`、`skillset`（自动分块与向量化）、`index` 和 `indexer`。
   - **配置知识库属性**：
     - 将知识库命名为 `travel-policy-kb`。
     - 在 **Chat completion model** 中选择项目里的 `gpt-4.1-mini` 或 `gpt-5-mini` 部署（`System assigned identity`）。
     - 将 **Retrieval reasoning effort** 设为 `Low`，点击创建。

#### 第三步：在门户测试复合查询并挂载到 Agent
1. 等待知识源索引状态变为 **Completed** 后，在 `travel-policy-kb` 的测试对话窗发送复合问题：
   ```text
   我去上海出差3天，获得了项目特别批准，最后一天晚上22:30才下飞机。请帮我算一下每天餐费上限、每晚住宿上限，以及下飞机打车去酒店怎么报销？
   ```
2. **核对检索结果与 Activity 日志**：
   - 展开响应下方的 **Activity（活动）**：确认 `modelQueryPlanning` 将该复合问题拆解为了「特别批准境内差旅餐费标准」「上海一线城市住宿标准」「夜间 22:00 后抵达打车报销规则」多个并行子查询。
   - 展开 **References（引用）**：确认同时召回了 `travel-policy.txt` 与 `hotel-standard.txt` 的对应分块。
3. 切换到左侧 **Build → Agents**，选中或新建你的差旅助手 Agent，在 **Knowledge** 区域添加 `travel-policy-kb`，即可在 Agent Playground 中直接进行带溯源引用的多轮对话。

---

### 3.2 路线 B：Python SDK 端到端快速入门（全代码构建与多轮检索）

如果你希望通过代码完全掌控索引 Schema、知识源与知识库的创建及调用，可运行以下完整脚本。该脚本会在 Foundry IQ 中创建支持语义重排与自动向量化的索引，注入制度切片，封装为 `SearchIndexKnowledgeSource` 与 `KnowledgeBase`，并执行两轮带上下文的 Agentic Retrieval。

```python
import os
from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchIndexingBufferedSender
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    AzureOpenAIVectorizer,
    AzureOpenAIVectorizerParameters,
    HnswAlgorithmConfiguration,
    KnowledgeBase,
    KnowledgeBaseAzureOpenAIModel,
    KnowledgeSourceReference,
    SearchField,
    SearchIndex,
    SearchIndexFieldReference,
    SearchIndexKnowledgeSource,
    SearchIndexKnowledgeSourceParameters,
    SemanticConfiguration,
    SemanticField,
    SemanticPrioritizedFields,
    SemanticSearch,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.knowledgebases import KnowledgeBaseRetrievalClient
from azure.search.documents.knowledgebases.models import (
    KnowledgeBaseMessage,
    KnowledgeBaseMessageTextContent,
    KnowledgeBaseRetrievalRequest,
    KnowledgeRetrievalLowReasoningEffort,
    SearchIndexKnowledgeSourceParams,
)

# 1. 读取环境配置（使用 az login 免密认证）
search_endpoint = os.environ["SEARCH_ENDPOINT"]          # 如 https://my-search.search.windows.net
aoai_endpoint = os.environ["AOAI_ENDPOINT"]              # 如 https://my-foundry.openai.azure.com
embedding_deployment = os.environ.get("EMBEDDING_DEPLOYMENT", "text-embedding-3-large")
embedding_model = os.environ.get("EMBEDDING_MODEL", "text-embedding-3-large")
chat_deployment = os.environ.get("CHAT_DEPLOYMENT", "gpt-4.1-mini")
chat_model = os.environ.get("CHAT_MODEL", "gpt-4.1-mini")

index_name = "travel-policy-idx"
ks_name = "travel-policy-idx-ks"
kb_name = "travel-policy-kb"

credential = DefaultAzureCredential()
index_client = SearchIndexClient(endpoint=search_endpoint, credential=credential)

# 2. 创建满足 Agentic Retrieval 要求的搜索索引（需包含 SemanticConfiguration 与 Vectorizer）
index = SearchIndex(
    name=index_name,
    fields=[
        SearchField(name="id", type="Edm.String", key=True, filterable=True, sortable=True),
        SearchField(name="doc_title", type="Edm.String", filterable=True, searchable=True),
        SearchField(name="clause_number", type="Edm.String", filterable=True),
        SearchField(name="page_chunk", type="Edm.String", searchable=True),
        SearchField(
            name="chunk_vector",
            type="Collection(Edm.Single)",
            stored=False,
            vector_search_dimensions=3072,
            vector_search_profile_name="hnsw_profile",
        ),
    ],
    vector_search=VectorSearch(
        profiles=[
            VectorSearchProfile(
                name="hnsw_profile",
                algorithm_configuration_name="hnsw_alg",
                vectorizer_name="aoai_vectorizer",
            )
        ],
        algorithms=[HnswAlgorithmConfiguration(name="hnsw_alg")],
        vectorizers=[
            AzureOpenAIVectorizer(
                vectorizer_name="aoai_vectorizer",
                parameters=AzureOpenAIVectorizerParameters(
                    resource_url=aoai_endpoint,
                    deployment_name=embedding_deployment,
                    model_name=embedding_model,
                ),
            )
        ],
    ),
    semantic_search=SemanticSearch(
        default_configuration_name="semantic_config",
        configurations=[
            SemanticConfiguration(
                name="semantic_config",
                prioritized_fields=SemanticPrioritizedFields(
                    title_field=SemanticField(field_name="doc_title"),
                    content_fields=[SemanticField(field_name="page_chunk")],
                ),
            )
        ],
    ),
)
index_client.create_or_update_index(index)
print(f"[1/5] 索引 '{index_name}' 创建成功。")

# 3. 上传制度文档切片（示例省略真实向量，仅演示全文+语义重排；若配了向量字段也可由 Skillset 自动生成）
sample_docs = [
    {
        "id": "policy-meal-02",
        "doc_title": "差旅制度（教学示例）",
        "clause_number": "第 2 条",
        "page_chunk": "第 2 条：境内差旅餐费每天最多报销 120 元；项目特别批准的境内差旅每天最多报销 180 元。",
    },
    {
        "id": "policy-submit-03",
        "doc_title": "差旅制度（教学示例）",
        "clause_number": "第 3 条",
        "page_chunk": "第 3 条：报销申请须在行程结束后 30 个自然日内提交，并附发票及行程凭证。",
    },
    {
        "id": "hotel-tier1-01",
        "doc_title": "差旅住宿与交通补充规定（2026版）",
        "clause_number": "第 1 条",
        "page_chunk": "第 1 条：一线城市（北京、上海、广州、深圳）普通员工住宿标准上限为 600 元/晚；二线及以下城市上限为 400 元/晚。",
    },
    {
        "id": "hotel-taxi-02",
        "doc_title": "差旅住宿与交通补充规定（2026版）",
        "clause_number": "第 2 条",
        "page_chunk": "第 2 条：夜间 22:00 后抵达机场或火车站的员工，可凭行程单实报实销打车费用；其余时段市内交通按每日 80 元包干。",
    },
]

with SearchIndexingBufferedSender(
    endpoint=search_endpoint, index_name=index_name, credential=credential
) as sender:
    sender.upload_documents(documents=sample_docs)
print(f"[2/5] 已上传 {len(sample_docs)} 条制度切片。")

# 4. 创建 SearchIndexKnowledgeSource（指定引用中需暴露的可读元数据字段）
ks = SearchIndexKnowledgeSource(
    name=ks_name,
    description="企业差旅与住宿交通制度知识源",
    search_index_parameters=SearchIndexKnowledgeSourceParameters(
        search_index_name=index_name,
        source_data_fields=[
            SearchIndexFieldReference(name="id"),
            SearchIndexFieldReference(name="doc_title"),
            SearchIndexFieldReference(name="clause_number"),
            SearchIndexFieldReference(name="page_chunk"),
        ],
    ),
)
index_client.create_or_update_knowledge_source(knowledge_source=ks)
print(f"[3/5] 知识源 '{ks_name}' 创建成功。")

# 5. 创建 KnowledgeBase（启用 answerSynthesis 与 low 推理规划）
aoai_model_params = AzureOpenAIVectorizerParameters(
    resource_url=aoai_endpoint,
    deployment_name=chat_deployment,
    model_name=chat_model,
)
kb = KnowledgeBase(
    name=kb_name,
    knowledge_sources=[KnowledgeSourceReference(name=ks_name)],
    models=[KnowledgeBaseAzureOpenAIModel(azure_open_ai_parameters=aoai_model_params)],
    output_mode="answerSynthesis",
    answer_instructions="请严格依据检索到的制度条款用中文简洁作答，明确列出金额、期限并保留引用标记。",
)
index_client.create_or_update_knowledge_base(kb)
print(f"[4/5] 知识库 '{kb_name}' 创建成功。")

# 6. 执行多轮 Agentic Retrieval 并审查 Activity 与 References
kb_client = KnowledgeBaseRetrievalClient(
    endpoint=search_endpoint, knowledge_base_name=kb_name, credential=credential
)

conversation_messages = [
    KnowledgeBaseMessage(
        role="user",
        content=[
            KnowledgeBaseMessageTextContent(
                text="我去上海出差，没有特别批准，每天餐费和每晚住宿最多能报多少？回程后多久内必须交报销单？"
            )
        ],
    )
]

request = KnowledgeBaseRetrievalRequest(
    messages=conversation_messages,
    retrieval_reasoning_effort=KnowledgeRetrievalLowReasoningEffort(),
    include_activity=True,
    knowledge_source_params=[
        SearchIndexKnowledgeSourceParams(
            knowledge_source_name=ks_name,
            include_references=True,
            include_reference_source_data=True,
            always_query_source=True,
        )
    ],
)

result = kb_client.retrieve(request)
answer_text = result.response[0].content[0].text
print("\n=== 第一轮合成回答 ===")
print(answer_text)

print("\n=== 第一轮 Activity 执行轨迹 ===")
for act in result.activity or []:
    print(f"- [{act.id}] type={act.type} | details={act.as_dict()}")

print("\n=== 第一轮 References 原文溯源 ===")
for ref in result.references or []:
    print(f"- ref_id={ref.id} | score={getattr(ref, 'reranker_score', None)} | data={getattr(ref, 'source_data', None)}")

# 7. 第二轮追问（利用多轮对话历史自动消解指代）
conversation_messages.append(
    KnowledgeBaseMessage(role="assistant", content=[KnowledgeBaseMessageTextContent(text=answer_text)])
)
conversation_messages.append(
    KnowledgeBaseMessage(
        role="user",
        content=[KnowledgeBaseMessageTextContent(text="如果那趟行程拿到了项目特别批准，而且航班是晚上22:45落地呢？")],
    )
)

followup_result = kb_client.retrieve(
    KnowledgeBaseRetrievalRequest(
        messages=conversation_messages,
        retrieval_reasoning_effort=KnowledgeRetrievalLowReasoningEffort(),
        include_activity=True,
        knowledge_source_params=[
            SearchIndexKnowledgeSourceParams(
                knowledge_source_name=ks_name,
                include_references=True,
                include_reference_source_data=True,
            )
        ],
    )
)
print("\n=== 第二轮追问回答 ===")
print(followup_result.response[0].content[0].text)
```

---

<a id="knowledge-sources"></a>
## 4. 功能操作演示一：知识源（Knowledge Sources）全场景配置 (`#knowledge-sources`)

### 4.1 12 种内置知识源选型全景表

Foundry IQ 支持将单个或多个不同种类的 `Knowledge Source` 挂载到同一个 `Knowledge Base` 中：

| 知识源类型 (`kind`) | 类别 | 数据处理机制 | 权限与引用特性 | 适用场景 |
| :--- | :--- | :--- | :--- | :--- |
| **`searchIndex`** | 索引型 | 包装已有的 Search 索引（BYO Index） | 支持自定义安全过滤字段或 ACL 元数据；返回索引文档 Citation URL | 需要精细控制自定义分词器、自定义 Skillset 或复用存量索引 |
| **`azureBlob`** | 索引型 | 自动生成 Blob/ADLS Gen2 索引器管线（含分块、向量化、多模态图片口述化） | 原生支持 `ingestionPermissionOptions`（`acl` / `rbacScope`）与原始 Blob Citation URL | 海量企业 PDF/Word/PPT/图片非结构化文档库 |
| **`file`** | 索引型 | 直接向 Foundry IQ 上传文件，自动生成受管索引（免外部存储与定时轮询） | 服务受管存储，适合固定静态参考集 | 快速构建无需外部存储账户的独立知识包 |
| **`azureSql`** | 索引型 | 从 Azure SQL 表或视图自动生成索引器，每行映射为一个逻辑文档 | 配置 `embeddingColumns` 时自动生成向量化 Skillset | 结构化主数据、产品目录、费率表语义检索 |
| **`oneLake`** | 索引型 | 从 Microsoft Fabric OneLake Lakehouse 自动生成索引器管线 | 支持提取文档内嵌图片与增量同步 | 将数据湖中的非结构化文档纳入高并发检索索引 |
| **`indexedSharePoint`** | 索引型 | 从选定 SharePoint 站点自动生成索引管线并创建可搜索副本 | 需显式开启文档权限同步流程，查询时按用户身份过滤 | 需要亚秒级检索延迟、结合图片资产提取的 SharePoint 知识库 |
| **`remoteSharePoint`** *(Preview)* | 远程型 | 不落盘到 Search；查询时通过 M365 Copilot Retrieval API 实时检索 | 强制透传用户 Entra 令牌（`x-ms-query-source-authorization`），由 SharePoint 原生鉴权 | 零数据复制、严格遵循 M365 实时权限与 Purview 策略 |
| **`fabricDataAgent`** *(Preview)* | 远程型 | 查询时实时调用 Microsoft Fabric Data Agent 获取分析结论与图表资源 | 透传终端用户身份，遵循 Fabric / OneLake 数据权限 | 让问答助手直接消费湖仓/数仓中的聚合分析能力 |
| **`fabricOntology`** *(Preview)* | 远程型 | 查询时实时检索 Microsoft Fabric 业务本体中的实体与关系 | 透传终端用户身份 | 围绕供应链、客户 360 等业务实体图谱进行关系推理 |
| **`workIq`** *(Preview)* | 远程型 | 查询时从 Work IQ 实时拉取 M365 邮件、会议、聊天与协作上下文 | 严格按当前登录用户的 M365 个人与组织图谱权限隔离 | 结合最新会议纪要、项目群聊讨论回答工作进展问题 |
| **`mcpServer`** *(Preview)* | 远程型 | 查询时实时调用外部 MCP Server 暴露的工具获取动态业务数据 | 支持工具级 `resultsProcessing` 控制 | 将 ERP/工单等实时 MCP 工具直接作为知识源并入检索管线 |
| **`web`** | 远程型 | 查询时通过 Microsoft Bing Custom Search 实时检索公网内容并由 LLM 生成带引用的摘要 | 支持配置域名白名单（`allowedDomains`）与黑名单（`blockedDomains`） | 补充外部最新行业资讯、法规官网或公开文档站点 |

> **合规提醒**：向 `web` 知识源发送的查询词会离开 Azure 合规边界发往 Bing 服务；严禁将内部机密文本、员工工号或未公开财务数据拼入包含 `web` 知识源的查询中。

### 4.2 实操演示 1：创建全托管 Azure Blob 知识源（含多模态图片口述化与 RBAC/ACL 权限同步）

创建 `azureBlob` 知识源时，Foundry IQ 会在后台自动生成 `datasource`、`skillset`、`index` 与 `indexer` 四个托管资源。以下示例展示如何通过 Python SDK 与 REST API 配置**托管身份连接、多模态图片口述化（Image Verbalization）与权限元数据摄取**：

#### Python SDK 示例
```python
from azure.identity import DefaultAzureCredential
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    AzureBlobKnowledgeSource,
    AzureBlobKnowledgeSourceParameters,
    AzureOpenAIVectorizerParameters,
    KnowledgeBaseAzureOpenAIModel,
    KnowledgeSourceAzureOpenAIVectorizer,
    KnowledgeSourceContentExtractionMode,
    KnowledgeSourceIngestionParameters,
)
from azure.search.documents.knowledgebases.models import KnowledgeSourceNetworkAccessMode

index_client = SearchIndexClient(endpoint=search_endpoint, credential=DefaultAzureCredential())

blob_ks = AzureBlobKnowledgeSource(
    name="enterprise-blob-ks",
    description="从 Azure Blob 自动分块、向量化并同步权限的企业制度源",
    azure_blob_parameters=AzureBlobKnowledgeSourceParameters(
        # 使用 ResourceId 格式免密钥连接字符串，由 Search 托管身份认证
        connection_string=f"ResourceId={ os.environ['STORAGE_RESOURCE_ID'] };",
        container_name="enterprise-policies",
        folder_path=None,
        is_adls_gen2=False,
        ingestion_parameters=KnowledgeSourceIngestionParameters(
            network_access_mode=KnowledgeSourceNetworkAccessMode.PUBLIC,
            disable_image_verbalization=False,  # 开启图片口述化：用多模态模型将文档内架构图/表格图转为可搜索文本
            content_extraction_mode=KnowledgeSourceContentExtractionMode.STANDARD,
            chat_completion_model=KnowledgeBaseAzureOpenAIModel(
                azure_open_ai_parameters=AzureOpenAIVectorizerParameters(
                    resource_url=aoai_endpoint,
                    deployment_name="gpt-4.1-mini",
                    model_name="gpt-4.1-mini",
                )
            ),
            embedding_model=KnowledgeSourceAzureOpenAIVectorizer(
                azure_open_ai_parameters=AzureOpenAIVectorizerParameters(
                    resource_url=aoai_endpoint,
                    deployment_name="text-embedding-3-large",
                    model_name="text-embedding-3-large",
                )
            ),
            # 同步存储 RBAC 作用域或 POSIX ACL（ADLS Gen2 可选 "acl"）
            ingestion_permission_options=["rbacScope"],
        ),
    ),
)

index_client.create_or_update_knowledge_source(blob_ks)

# 查看自动生成的底层四件套资源名称 (createdResources)
created_ks = index_client.get_knowledge_source("enterprise-blob-ks")
print("自动生成的底层摄取资源：", created_ks.as_dict().get("azureBlobParameters", {}).get("createdResources"))
```

### 4.3 实操演示 2：创建受控域名的 Web 实时知识源

当你希望知识库在内部文档之外，仅从指定的权威公开网站（如微软官方文档或国家税务总局官网）补充外部知识时，可创建限定 `allowedDomains` 的 `web` 知识源：

```python
from azure.search.documents.indexes.models import (
    WebKnowledgeSource,
    WebKnowledgeSourceDomain,
    WebKnowledgeSourceDomains,
    WebKnowledgeSourceParameters,
)

web_ks = WebKnowledgeSource(
    name="official-docs-web-ks",
    description="仅检索指定权威技术与政策域名的实时 Web 知识源",
    web_parameters=WebKnowledgeSourceParameters(
        domains=WebKnowledgeSourceDomains(
            allowed_domains=[
                WebKnowledgeSourceDomain(address="learn.microsoft.com", include_subpages=True),
            ],
            blocked_domains=[
                WebKnowledgeSourceDomain(address="bing.com", include_subpages=False),
            ],
        )
    ),
)

index_client.create_or_update_knowledge_source(web_ks)
print(f"Web 知识源 '{web_ks.name}' 创建成功。")
```

随后只需在 `KnowledgeBase` 的 `knowledge_sources` 列表中同时引用 `enterprise-blob-ks` 与 `official-docs-web-ks`，查询规划器便会在一次请求中同时协调内部制度与外部权威网页。

---

<a id="retrieval-tuning"></a>
## 5. 功能操作演示二：推理深度（Reasoning Effort）、输出模式与流式调优 (`#retrieval-tuning`)

### 5.1 四级推理深度（Retrieval Reasoning Effort）选型对比

`retrievalReasoningEffort` 既可在创建 `KnowledgeBase` 时设为默认值，也可在每次 `retrieve` 请求中按需覆盖：

| 推理级别 (`kind`) | API 要求 | 核心执行逻辑 | 适用场景与限制 |
| :--- | :--- | :--- | :--- |
| **`minimal`** | `2026-10-01` (GA) | 跳过 LLM 查询规划，直接将请求中的 `intents` 并行发往**所有候选知识源**（忽略 `alwaysQuerySource: false`） | 延迟最低、零规划 Token 消耗；调用方已在外部完成意图提取；**不支持传入 `messages` 对话历史** |
| **`low`** | `2026-10-01` (GA) | 执行**单轮** LLM 查询规划：结合对话历史拆解子查询、改写同义表述并动态选择相关知识源子集 | 推荐作为多轮对话与多源知识库的默认级别，兼顾准确率与响应速度 |
| **`medium`** | `2026-10-01` (GA) | 在 `low` 基础上增加 **L3 语义分类器（Semantic Classifier）**：若首轮检索结果不足以完整回答问题，自动基于已有信息构造补充查询执行**第 2 轮迭代检索**（上限重试 1 次），并按 `0.0 ~ 4.0` 执行 L3 重打分 | 适合跨多份长文档拼图、复杂合规条款核对；会增加第 2 轮延迟与输入 Token 消耗；需位于受支持区域 |
| **`auto`** | `2026-11-01-preview` | 需同时配置 `microsoftRetriever1` 与外部 LLM：单意图请求先走快速置信度通道，不足时自动升级至 Microsoft Retriever 1 深度规划乃至外部 LLM 的 `medium` 级别 | 流量中同时包含简单 FAQ 与高难度多跳问题，希望由平台自适应调度推理成本 |

### 5.2 实操演示 1：GA `2026-10-01` 免模型 `minimal` 抽取式检索与精细配额控制

当你不需要知识库代为调用 LLM 生成自然语言，只希望以最低延迟拿回高相关性原文分块（`extractiveData`）交由上层 Agent 自行推理时，使用以下模式：

```python
from azure.search.documents.knowledgebases import KnowledgeBaseRetrievalClient
from azure.search.documents.knowledgebases.models import (
    KnowledgeBaseRetrievalRequest,
    KnowledgeRetrievalMinimalReasoningEffort,
    KnowledgeRetrievalSemanticIntent,
    SearchIndexKnowledgeSourceParams,
)

kb_client = KnowledgeBaseRetrievalClient(
    endpoint=search_endpoint,
    knowledge_base_name=kb_name,
    credential=DefaultAzureCredential(),
    api_version="2026-10-01",
)

minimal_request = KnowledgeBaseRetrievalRequest(
    # minimal 模式必须传入 intents，不可传 messages
    intents=[
        KnowledgeRetrievalSemanticIntent(search="境内差旅特别批准餐费上限"),
        KnowledgeRetrievalSemanticIntent(search="一线城市上海住宿报销标准"),
    ],
    retrieval_reasoning_effort=KnowledgeRetrievalMinimalReasoningEffort(),
    output_mode="extractiveData",          # 返回抽取式原文片段而非合成自然语言
    include_activity=True,
    max_runtime_in_seconds=30,             # 范围 10 ~ 600 秒（默认 90 秒）
    max_output_documents=5,                # 全局去重后最多保留的文档数（1 ~ 200）
    max_output_size_in_tokens=5000,        # Grounding 输出 Token 预算下限为 5000
    knowledge_source_params=[
        SearchIndexKnowledgeSourceParams(
            knowledge_source_name=ks_name,
            always_query_source=True,
            fail_on_error=True,            # 若该核心制度源检索失败则整体请求报错，避免静默漏检
            include_references=True,
            include_reference_source_data=True,
            max_output_documents=50,       # 单源候选裁剪上限（50 ~ 200）
            reranker_threshold=2.2,        # L2/L3 语义重排最低得分阈值（0.0 ~ 4.0）
            filter_add_on="doc_title eq '差旅制度（教学示例）'",  # 与知识源底层 baseFilter 以 AND 组合
        )
    ],
)

response = kb_client.retrieve(minimal_request)
for msg in response.response:
    for part in msg.content:
        print("抽取式 Grounding 内容：\n", part.text)
```

### 5.3 实操演示 2：切换 `medium` 深度迭代检索或配置 `auto`（Microsoft Retriever 1）

#### 1. 在单次请求中开启 `medium` 二次迭代检索
```python
from azure.search.documents.knowledgebases.models import KnowledgeRetrievalMediumReasoningEffort

medium_request = KnowledgeBaseRetrievalRequest(
    messages=[
        KnowledgeBaseMessage(
            role="user",
            content=[
                KnowledgeBaseMessageTextContent(
                    text="对比普通境内差旅与项目特别批准差旅的餐费差异，并说明夜间航班抵达后的市内交通与报销提交时限要求。"
                )
            ],
        )
    ],
    retrieval_reasoning_effort=KnowledgeRetrievalMediumReasoningEffort(),
    include_activity=True,
)
medium_result = kb_client.retrieve(medium_request)
```

#### 2. 使用 REST `2026-11-01-preview` 配置 Microsoft Retriever 1 + `auto` 推理深度
```http
PUT {{search-endpoint}}/knowledgebases/travel-policy-auto-kb?api-version=2026-11-01-preview
Authorization: Bearer {{search-access-token}}
Content-Type: application/json

{
  "name": "travel-policy-auto-kb",
  "knowledgeSources": [
    { "name": "travel-policy-idx-ks" }
  ],
  "models": [
    { "kind": "microsoftRetriever1" },
    {
      "kind": "azureOpenAI",
      "azureOpenAIParameters": {
        "resourceUri": "{{aoai-endpoint}}",
        "deploymentId": "gpt-4.1-mini",
        "modelName": "gpt-4.1-mini"
      }
    }
  ],
  "retrievalReasoningEffort": {
    "kind": "auto"
  },
  "outputMode": "answerSynthesis"
}
```

### 5.4 实操演示 3：绕过语义重排（`"resultsProcessing": "none"`）

对于按精确 SKU 编码、单据号或已经在底层按特定顺序排好序的知识源（如 `product-catalog-ks` 或部分 MCP 工具源），可在 `2026-11-01-preview` 中将 `results_processing` 设为 `"none"` 以跳过语义重排并保留底层顺序：

> **避坑注意**：当某个知识源的 `results_processing` 解析为 `"none"` 时，**严禁在同一 `knowledgeSourceParams` 中设置 `reranker_threshold`**，否则服务端会直接返回 `400 Bad Request`。

```python
bypass_rerank_request = KnowledgeBaseRetrievalRequest(
    intents=[KnowledgeRetrievalSemanticIntent(search="第 2 条 120 元")],
    include_activity=True,
    knowledge_source_params=[
        SearchIndexKnowledgeSourceParams(
            knowledge_source_name=ks_name,
            always_query_source=True,
            include_references=True,
            results_processing="none",  # 绕过 L2 重排，返回的 reference.reranker_score 将为 None
        )
    ],
)
```

### 5.5 实操演示 4：通过 SSE（Server-Sent Events）流式监听检索进度

在 `2026-10-01`（GA）及 `2026-11-01-preview` 中，只需在调用 `retrieve` 时将 HTTP 请求头设为 `Accept: text/event-stream`（请求体保持不变），即可实时接收子查询启动、完成、引用生成与最终响应的生命周期事件，非常适合在前端 UI 展示“正在规划查询 → 正在检索制度库 → 已找到 3 篇依据”的实时状态：

```python
import json
import requests
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

token_provider = get_bearer_token_provider(DefaultAzureCredential(), "https://search.azure.com/.default")
url = f"{search_endpoint}/knowledgebases('{kb_name}')/retrieve?api-version=2026-10-01"

headers = {
    "Authorization": f"Bearer {token_provider()}",
    "Content-Type": "application/json",
    "Accept": "text/event-stream",  # 显式声明 SSE 流式响应
}

payload = {
    "intents": [{"type": "semantic", "search": "境内差旅餐费与报销提交期限"}],
    "retrievalReasoningEffort": {"kind": "minimal"},
    "outputMode": "extractiveData",
    "includeActivity": True,
    "knowledgeSourceParams": [
        {
            "knowledgeSourceName": ks_name,
            "kind": "searchIndex",
            "alwaysQuerySource": True,
            "includeReferences": True,
        }
    ],
}

with requests.post(url, headers=headers, json=payload, stream=True, timeout=60) as resp:
    resp.raise_for_status()
    current_event = None
    for raw_line in resp.iter_lines(decode_unicode=True):
        if not raw_line or raw_line.startswith(":"):
            continue  # 跳过空行与 ': heartbeat' 心跳包
        if raw_line.startswith("event:"):
            current_event = raw_line.split(":", 1)[1].strip()
        elif raw_line.startswith("data:"):
            data_obj = json.loads(raw_line.split(":", 1)[1].strip())
            print(f"[SSE Event: {current_event}] -> {json.dumps(data_obj, ensure_ascii=False)[:160]}...")
```

典型 SSE 事件流顺序如下：
1. `event: retrieval.started`：返回 `requestId` 与生效的 `outputMode`。
2. `event: activity.started` / `event: activity.completed`：实时播报每个知识源子查询或模型规划步骤的启动与完成耗时。
3. `event: references.completed`：返回命中的引用文档元数据数组。
4. `event: response.completed`：返回最终合成或抽取出的完整响应负载。

---

<a id="agent-mcp-acl"></a>
## 6. 功能操作演示三：Foundry Agent MCP 接入与文档级 ACL 权限隔离 (`#agent-mcp-acl`)

### 6.1 知识库 MCP 端点契约

每个 Foundry IQ 知识库都原生暴露一个受管 MCP 服务端点，固定暴露唯一标准工具 **`knowledge_base_retrieve`**：

```text
{search_service_endpoint}/knowledgebases/{knowledge_base_name}/mcp?api-version=2026-11-01-preview
```

### 6.2 实操演示 1：创建 `RemoteTool` 项目连接并绑定到 Foundry Prompt Agent

#### 第一步：确保 Foundry 项目拥有系统托管身份并具备 Search 读取权限
```bash
# 获取 Foundry 项目的托管身份 Principal ID，并授予 Search Index Data Reader
export PROJECT_PRINCIPAL_ID=$(az resource show \
  --ids "/subscriptions/$SUBSCRIPTION_ID/resourceGroups/$RESOURCE_GROUP/providers/Microsoft.CognitiveServices/accounts/$FOUNDRY_ACCOUNT_NAME/projects/$FOUNDRY_PROJECT_NAME" \
  --api-version 2025-10-01-preview \
  --query "identity.principalId" -o tsv)

az role assignment create \
  --assignee-object-id "$PROJECT_PRINCIPAL_ID" \
  --assignee-principal-type ServicePrincipal \
  --role "Search Index Data Reader" \
  --scope "$SEARCH_RESOURCE_ID"
```

#### 第二步：通过 Python 创建 `ProjectManagedIdentity` 类型的 `RemoteTool` 连接
```python
import os
import requests
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

credential = DefaultAzureCredential()
project_resource_id = os.environ["PROJECT_RESOURCE_ID"]  # /subscriptions/.../providers/Microsoft.CognitiveServices/accounts/<acct>/projects/<proj>
search_endpoint = os.environ["SEARCH_ENDPOINT"]
kb_name = "travel-policy-kb"
connection_name = "travel-policy-kb-mcp-conn"

mcp_endpoint = f"{search_endpoint}/knowledgebases/{kb_name}/mcp?api-version=2026-11-01-preview"
arm_token = get_bearer_token_provider(credential, "https://management.azure.com/.default")()

conn_url = (
    f"https://management.azure.com{project_resource_id}"
    f"/connections/{connection_name}?api-version=2025-10-01-preview"
)
conn_payload = {
    "name": connection_name,
    "type": "Microsoft.MachineLearningServices/workspaces/connections",
    "properties": {
        "authType": "ProjectManagedIdentity",
        "category": "RemoteTool",
        "target": mcp_endpoint,
        "isSharedToAll": True,
        "audience": "https://search.azure.com/",
        "metadata": {"ApiType": "Azure"},
    },
}

resp = requests.put(
    conn_url,
    headers={"Authorization": f"Bearer {arm_token}", "Content-Type": "application/json"},
    json=conn_payload,
    timeout=30,
)
resp.raise_for_status()
print(f"项目连接 '{connection_name}' 创建成功。")
```

### 6.3 实操演示 2：通过 `structured_inputs` 按请求动态透传员工身份（文档级 ACL 强制隔离）

当知识库中包含带权限保护的内容（如开启了 `ingestionPermissionOptions` 的 Blob/SharePoint 索引，或 Remote SharePoint / Fabric / Work IQ 远程源）时，Foundry IQ 通过 **`x-ms-query-source-authorization`** 请求头识别当前提问员工的真实身份，在检索层直接过滤掉无权访问的文档。

- **直接用户调用**：若调用 Agent 的主体本身就是终端员工的 Entra 身份，Foundry Agent Service 会自动从调用上下文注入该请求头。
- **后端应用代理调用（显式透传模式）**：当你的业务后端代表不同登录员工调用 Agent 时，可在 Agent 定义中声明 `structured_inputs` 占位符，并在每次 `responses.create` 时传入该员工专属的 Foundry IQ 令牌（如通过 OBO 流换取的 `https://search.azure.com/.default` 令牌）：

```python
import os
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import MCPTool, PromptAgentDefinition, StructuredInputDefinition
from azure.identity import DefaultAzureCredential, get_bearer_token_provider

credential = DefaultAzureCredential()
project_endpoint = os.environ["PROJECT_ENDPOINT"]  # https://<account>.services.ai.azure.com/api/projects/<project>
search_endpoint = os.environ["SEARCH_ENDPOINT"]
kb_name = "travel-policy-kb"
connection_name = "travel-policy-kb-mcp-conn"
agent_name = "travel-policy-iq-agent"
mcp_endpoint = f"{search_endpoint}/knowledgebases/{kb_name}/mcp?api-version=2026-11-01-preview"

project_client = AIProjectClient(endpoint=project_endpoint, credential=credential)

# 1. 定义强约束指令：强制调用知识库工具并保留标准引用格式
instructions = """
你是企业差旅与行政制度问答助手。
1. 回答任何制度、报销标准或流程问题时，必须先调用 `knowledge-base` MCP 工具（`knowledge_base_retrieve`），严禁凭自身训练记忆猜测。
2. 每次引用知识库内容时，必须保留源引用标注，格式为：`【message_idx:search_idx†source_name】`。
3. 若知识库返回结果中没有相关规定，必须明确回复“现有授权制度库中未找到相关规定”，不得编造金额或条款。
"""

# 2. 配置 MCPTool，将 x-ms-query-source-authorization 绑定到结构化输入占位符 {{search_auth_token}}
mcp_kb_tool = MCPTool(
    server_label="knowledge-base",
    server_url=mcp_endpoint,
    require_approval="never",
    allowed_tools=["knowledge_base_retrieve"],
    project_connection_id=connection_name,
    headers={
        "x-ms-query-source-authorization": "{{search_auth_token}}"
    },
)

# 3. 创建包含 structured_inputs 契约的 Agent 版本
agent = project_client.agents.create_version(
    agent_name=agent_name,
    definition=PromptAgentDefinition(
        model=os.environ.get("CHAT_DEPLOYMENT", "gpt-4.1-mini"),
        instructions=instructions,
        tools=[mcp_kb_tool],
        structured_inputs={
            "search_auth_token": StructuredInputDefinition(
                description="当前提问员工的 Foundry IQ (https://search.azure.com/.default) Bearer Token",
                required=True,
                schema={"type": "string"},
            )
        },
    ),
)
print(f"已发布权限感知 Agent: {agent.name} (version={agent.version})")

# 4. 调用 Agent：每次请求动态注入当前登录员工的 Search 访问令牌（生产中请传入该员工的 OBO Token）
user_search_token = get_bearer_token_provider(credential, "https://search.azure.com/.default")()

openai_client = project_client.get_openai_client(agent_name=agent.name)
conversation = openai_client.conversations.create()

response = openai_client.responses.create(
    conversation=conversation.id,
    input="我去上海出差获批了特别批准，每天餐费和每晚住宿上限分别是多少？",
    extra_body={
        "structured_inputs": {
            "search_auth_token": user_search_token
        }
    },
)

print("\n=== Agent 最终回答 ===")
print(response.output_text)
```

---

<a id="validation-troubleshooting"></a>
## 7. 生产级验收矩阵、Activity 诊断排障与资源清理 (`#validation-troubleshooting`)

### 7.1 权限感知检索（Permission-Aware Retrieval）双账号正反向验收表

上线包含敏感部门制度（例如《高管差旅补充规定》仅限特定 Entra 组访问）的知识库前，**绝不能只用管理员账号在门户 Playground 测试通过就宣告完成**，必须使用**有权限账号（User A）**与**无权限普通账号（User B）**执行三层正反向验收：

| 验收层级 | 有权限员工（User A）预期表现 | 无权限员工（User B）预期表现 | 判定为高危漏洞的异常现象 |
| :--- | :--- | :--- | :--- |
| **1. 检索层 (`Activity` / `References`)** | `searchIndex` / `remoteSharePoint` 活动记录 `count > 0`，`references` 返回受限文档块 | **在 Search 检索层即过滤掉受限文档**，受限文档不出现在 `references` 中 | `references` 中仍包含受限文档块，仅靠 Prompt 让模型“对无权限用户保密”（极易被 Prompt Injection 绕过） |
| **2. 引用注解层 (`annotations`)** | 消息注解包含受限文档文件名、Citation URL 与条款号 | 消息注解中**完全不出现**受限文档标题、路径或摘要 | 正文虽然拒答，但前端引用卡片仍渲染出了《高管差旅补充规定.pdf》的文件名 |
| **3. 回答正文层 (`output_text`)** | 准确给出受限条款金额与依据 | 明确回复“现有授权制度库中未找到相关规定”或仅返回普通员工标准 | 暗示存在更高标准或泄露具体受限金额 |

### 7.2 Activity Log 关键诊断记录解读

当检索质量不理想或延迟偏高时，在请求中开启 `include_activity=True`，按以下顺序核查 `result.activity` 数组：

| `activity.type` 类型 | 含义与关键字段 | 排障与调优看点 |
| :--- | :--- | :--- |
| **`modelQueryPlanning`** | LLM 查询规划步骤（含 `input_tokens`、`output_tokens`、`elapsed_ms`） | 检查耗时是否占比过高；若简单固定查询耗时过长，可评估降级为 `minimal` 或引入 `auto` |
| **`searchIndex` / `azureBlob` / `web` 等** | 针对具体知识源执行的子查询记录（含 `knowledge_source_name`、`count`、`search_index_arguments.search`） | 核对 LLM 拆解出的实际搜索词（`search`）是否偏离原意；若 `count == 0`，说明该子查询未召回任何通过 `rerankerThreshold` 的文档 |
| **`agenticReasoning`** | 推理过程统计（含 `reasoning_tokens`、`retrieval_reasoning_effort`） | 确认本次请求实际生效的推理级别（如 `low` / `medium`）及推理 Token 开销 |
| **`modelWebSummarization`** | Web 知识源结果摘要步骤（含 `input_tokens`、`output_tokens`） | 仅在命中 `web` 知识源时出现；用于核算公网检索结果的 LLM 摘要成本 |
| **`modelAnswerSynthesis`** | 最终答案合成步骤（含 `input_tokens`、`output_tokens`、`elapsed_ms`） | 仅在 `outputMode: "answerSynthesis"` 时出现；若由上层 Foundry Agent 负责生成回答，可将知识库设为 `extractiveData` 省去此步二次生成耗时 |

### 7.3 常见故障排查速查表（Troubleshooting SOP）

| 故障现象 | 根因定位 | 解决措施 |
| :--- | :--- | :--- |
| **调用 `retrieve` 返回 `400 Bad Request`（提示 `rerankerThreshold` 无效）** | 请求或知识源配置了 `resultsProcessing: "none"`（绕过重排），但请求中同时传入了 `rerankerThreshold` | 当 `resultsProcessing` 为 `"none"` 时移除 `rerankerThreshold`，或将 `resultsProcessing` 改回 `"rerank"` |
| **调用 `retrieve` 返回 `400 Bad Request`（提示 `messages` 不受支持）** | `retrievalReasoningEffort` 设为了普通 `minimal`，但请求体传入了 `messages` 数组 | 普通 `minimal` 模式仅接受 `intents` 数组；如需直接传入多轮 `messages`，请将推理级别改为 `low`、`medium` 或 `auto` |
| **创建或运行知识库时报 `403 Forbidden`（模型调用失败）** | Foundry IQ 服务的系统托管身份未被授予 Foundry 资源上的 OpenAI 调用角色 | 为 Search 服务的托管身份在 Foundry 资源作用域分配 `Cognitive Services User` 与 `Cognitive Services OpenAI User` |
| **Agent 调用 MCP 知识库工具返回 `401/403`** | Foundry 项目托管身份缺少 Search 索引读取权限，或 `RemoteTool` 连接的 `audience` 配置错误 | 确认 `audience` 为 `"https://search.azure.com/"`，并为 Foundry 项目托管身份在 Search 服务上分配 `Search Index Data Reader` |
| **知识源索引器完成但向量检索不生效（退化为纯关键词检索）** | 自建索引包含了向量字段，但未在 `vectorSearch.profiles` 中绑定有效的 `vectorizer` | 检查索引定义中的 `VectorSearchProfile` 是否绑定了 `AzureOpenAIVectorizer`，以便检索引擎在查询时将子查询文本实时转为向量 |
| **尝试删除 Knowledge Source 时报错失败** | 该知识源当前仍被一个或多个 `KnowledgeBase` 引用 | 必须先删除引用它的 `KnowledgeBase`（或更新知识库移除对该知识源的引用），然后才能删除 `KnowledgeSource` |

### 7.4 安全清理练习资源

练习结束后，严格按照 **`Agent` → `Knowledge Base` → `Knowledge Source` → `自建 Index`** 的依赖顺序清理测试对象（注意：删除 `azureBlob` 等自动生成管线的知识源时，其自动创建的 `createdResources` 四件套会被级联清理；而包装自建索引的 `searchIndex` 知识源被删除时，原索引会安全保留）：

```python
# 按依赖逆序安全清理 Foundry IQ 练习对象
index_client.delete_knowledge_base("travel-policy-kb")
print("1. 已删除 Knowledge Base 'travel-policy-kb'")

index_client.delete_knowledge_source("travel-policy-idx-ks")
print("2. 已删除 Knowledge Source 'travel-policy-idx-ks'")

index_client.delete_index("travel-policy-idx")
print("3. 已删除自建索引 'travel-policy-idx'")
```
