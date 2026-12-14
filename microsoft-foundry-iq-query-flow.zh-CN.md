# Microsoft Foundry IQ 查询流程详解

**从一句差旅提问，到一份可以逐条核对的答案**

Foundry IQ（Azure AI Search）为应用和智能体提供企业知识检索能力。应用可以直接搜索索引，也可以把问题交给知识库（Knowledge Base），由知识库协调多个知识源，找出支撑回答的证据。本文聚焦后一条路径，即 **Agentic Retrieval（智能体检索）**。

一次知识库调用可以包含多条并行搜索。读懂整个过程，先抓住两个相互独立的选择。

| 需要做的决定 | 配置项 | 影响 |
|---|---|---|
| 谁来拆解问题，是否需要补查？ | `retrievalReasoningEffort` | 查询规划、知识源选择与检索轮次 |
| 谁来撰写答案？ | `outputMode` | 知识库返回证据，或调用模型直接生成带引用的答案 |

> **版本与示例范围**　本文以 Search REST API `2026-10-01` 正式版为主。涉及 `2026-11-01-preview` 的行为会单独标注。制度条款取自项目中的[差旅制度教学示例](./travel-policy.txt)。子查询、片段编号、响应、分数和耗时均为教学示例，未连接线上服务。
>
> **配套阅读**　若需要先创建索引、知识源和知识库，请参阅[Foundry IQ 操作手册](./microsoft-foundry-iq-manual.zh-CN.md)。流程图使用 Mermaid，可在支持 Mermaid 的 Markdown 阅读器中查看。

## 目录

1. [沿着一个问题看完整流程](#walkthrough)
2. [理解知识库、知识源与搜索索引](#architecture)
3. [发起一次 Retrieve 请求](#request)
4. [从上下文生成查询计划](#planning)
5. [并行检索与用户权限](#execution)
6. [从候选文档到有效证据](#ranking)
7. [什么时候需要第二轮检索](#effort)
8. [合并结果与生成答案](#output)
9. [从答案追溯到原文和实际查询](#trace)
10. [延迟、成本与排查顺序](#operations)
11. [差旅 Agent 的接入与验证](#practice)
12. [微软官方参考资料](#references)

<a id="walkthrough"></a>

## 1. 沿着一个问题看完整流程

> 我下周去深圳出差三天，项目已经特别批准了。每天餐费最多能报多少？三天合计多少？回来后多久要提交报销申请？需要什么材料？

这个问题包含四个诉求。下面两条制度提供了回答所需的规则。

> **第 2 条**　境内差旅餐费每天最多报销 120 元；项目特别批准的境内差旅每天最多报销 180 元。
>
> **第 3 条**　报销申请须在行程结束后 30 个自然日内提交，并附发票及行程凭证。

如果只找到第 2 条，即使餐费计算完全正确，用户仍然不知道何时提交、需要附什么材料。这个例子体现了**单条文档的相关性**和**整组证据的完整性**之间的区别。

```mermaid
flowchart TD
    U["用户问题与相关对话历史"] --> A["应用或 Foundry Agent"]
    A --> KB["知识库 Retrieve"]
    KB --> P{"本次如何规划？"}
    P -->|"普通 minimal"| I["使用调用方提供的检索意图"]
    P -->|"low 或 medium"| L["模型改写问题、拆解并选源"]
    I --> Q["在允许访问的范围内并行检索"]
    L --> Q
    Q --> R["语义重排与证据汇总"]
    R --> D{"medium 首轮且证据不足？"}
    D -->|"是"| F["针对缺口补查一次"]
    F --> Q
    D -->|"否"| B["去重并按输出预算保留证据"]
    B --> O{"如何输出？"}
    O -->|"extractiveData"| E["返回证据，由应用或 Agent 作答"]
    O -->|"answerSynthesis"| S["知识库生成带引用的答案"]
```

图中展示正式版的逻辑路径。各子查询可并行执行，补查需要等待首轮结果。用四个检查点即可验收这次回答。

| 用户想知道什么 | 依据 | 应得到的结论 |
|---|---|---|
| 每天上限 | 第 2 条，结合用户陈述的特批条件 | 适用特批标准时为 180 元 |
| 三天上限 | 每日标准与出差天数 | 三天都适用时，180 × 3 = 540 元 |
| 提交期限 | 第 3 条 | 行程结束后 30 个自然日内 |
| 所需材料 | 第 3 条 | 发票及行程凭证 |

**540 元是计算出的上限。** 制度能证明特批标准，用户说自己已获特批。若应用要执行实际报销，还需核对审批记录和真实支出。

<a id="architecture"></a>

## 2. 理解知识库、知识源与搜索索引

### 2.1 谁负责哪一步

| 组件 | 职责 | 在差旅案例中的作用 |
|---|---|---|
| 应用或 Foundry Agent | 管理对话、选择工具、协调业务操作 | 识别需要查询差旅制度，并保留“三天、已特批”等条件 |
| Knowledge Base（知识库） | 编排检索，管理可用知识源、模型与默认参数 | 决定查询哪些来源、如何汇总结果 |
| Knowledge Source（知识源） | 描述内容范围、访问方式与检索配置 | 指向差旅制度索引或远程财务资料 |
| Search Index（搜索索引） | 保存可检索字段、文本、向量和元数据 | 存储制度条款、标题和原文地址 |
| 规划模型与合成模型 | 分别用于规划检索和撰写答案，可使用同一部署 | 识别特批条件，或根据证据撰写回复 |
| Embedding Model（向量模型） | 将文本转换成向量 | 帮助匹配“吃饭”和“餐费” |
| Semantic Ranker（语义排序器） | 评估候选内容与子查询的相关程度 | 优先保留明确写出特批金额的片段 |
| Semantic Classifier（语义分类器） | 在 `medium` 下判断整体证据是否充分 | 发现缺少提交期限或凭证要求 |

### 2.2 数据在什么时候进入检索流程

```mermaid
flowchart LR
    subgraph Prep["建索引时"]
        D["制度原件"] --> C["解析、切片、可选向量化"]
        C --> X[("搜索索引")]
    end
    subgraph Query["查询时"]
        KB["知识库"] --> IK["索引型知识源"]
        KB --> RK["远程型知识源"]
        RK --> API["远程平台 API"]
    end
    IK --> X
```

| 维度 | 索引型知识源（Indexed） | 远程型知识源（Remote） |
|---|---|---|
| 数据位置 | 提前写入搜索索引 | 由原平台保存 |
| 查询路径 | 读取已建立的索引 | 查询时请求原平台 |
| 数据新鲜度 | 受最近一次成功索引时间影响 | 受远程平台自身的更新与检索机制影响 |
| 典型示例 | 已有 Search Index、Blob、ADLS Gen2 | Remote SharePoint、Fabric、Web |
| 权限执行 | 视索引权限配置和用户身份而定 | 受保护数据通常由远程平台执行授权 |

同一类数据可以有多种接入方式。例如 SharePoint 可采用索引型或远程型方案。选择时先确认更新时效、权限要求和区域支持，再核对[知识源类型及版本要求](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-overview#supported-knowledge-sources)。

### 2.3 与单次 RAG 检索的分工差异

基础 RAG（检索增强生成）常由应用构造一个查询，取回排名靠前的若干片段，再让模型回答。应用也可以自行实现拆题、路由和补查。使用 Foundry IQ 知识库后，这些工作可以由服务统一编排。应用仍需负责传递上下文、确定用户身份，以及处理审批、计算等外部业务操作。

<a id="request"></a>

## 3. 发起一次 Retrieve 请求

应用可通过 REST 或 SDK 直接访问知识库，也可由兼容 MCP（模型上下文协议）的 Agent 调用 `knowledge_base_retrieve` 工具。两种入口阅读的是同一个知识库。具体输入和返回能力受 API 版本、工具定义与知识库配置影响。

### 3.1 先跑通一条可诊断的请求

以下模板假设已有名为 `travel-kb` 的知识库，已绑定名为 `travel-policy-ks` 的搜索索引知识源，并已配置可用于规划和合成的模型。替换服务地址、令牌及资源名后使用。示例使用公开教学制度，受保护内容还需按[第 5 节](#execution)传递授权信息。

```http
POST https://<search-service>.search.windows.net/knowledgebases('travel-kb')/retrieve?api-version=2026-10-01
Authorization: Bearer <search-access-token>
Content-Type: application/json
Accept: application/json
```

请求体使用 `low` 规划一轮，并由知识库生成答案，便于直接观察引用。

```json
{
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "我去深圳出差三天，项目已特别批准。每天餐费最多报多少？三天合计多少？何时提交报销？需要哪些材料？"
        }
      ]
    }
  ],
  "retrievalReasoningEffort": { "kind": "low" },
  "outputMode": "answerSynthesis",
  "includeActivity": true,
  "maxRuntimeInSeconds": 30,
  "maxOutputDocuments": 10,
  "maxOutputSizeInTokens": 8000,
  "knowledgeSourceParams": [
    {
      "knowledgeSourceName": "travel-policy-ks",
      "kind": "searchIndex",
      "alwaysQuerySource": true,
      "includeReferences": true,
      "includeReferenceSourceData": true
    }
  ]
}
```

### 3.2 什么时候使用 messages 或 intents

- **`messages`** 适合多轮对话。调用方提供与问题相关的历史消息，让规划模型理解上下文。
- **`intents`** 适合调用方已经明确知道要搜什么的场景。可提交一个或多个语义检索意图。

同一次请求二选一。正式版的 `low` 和 `medium` 都支持这两种输入，普通 `minimal` 只接受 `intents`。下面的请求体可直接替换上一段请求体，用于对照检索结果。

```json
{
  "intents": [
    { "type": "semantic", "search": "项目特别批准的境内差旅餐费每日报销上限" },
    { "type": "semantic", "search": "差旅报销申请的提交期限和所需凭证" }
  ],
  "retrievalReasoningEffort": { "kind": "minimal" },
  "outputMode": "extractiveData",
  "includeActivity": true
}
```

这里的两条查询由调用方明确给出。普通 `minimal` 跳过模型规划，仍可执行并行检索和语义重排。

<a id="planning"></a>

## 4. 从上下文生成查询计划

### 4.1 补全省略的信息

假设对话分成三轮。

> **用户**　我要去深圳出差。\
> **用户**　三天，项目已经特别批准了。\
> **用户**　那每天能报多少餐费？回来需要什么材料？

单看最后一句，无法判断应适用普通标准还是特批标准。调用方把前两轮一起传入后，规划模型可以把问题改写为“项目特别批准的境内差旅，餐费每日上限和报销材料要求是什么”。知识库能利用本次请求提供的历史，应用需要负责保留和选择这些历史。

### 4.2 拆解问题并选择知识源

对第 1 节的完整提问，下面是一种可能的规划。示例文件只有一份，表格最后一列展示企业把资料分开保存后可能采用的路由。

| 子查询 | 需要查明的事实 | 多知识源部署时可能选择的目标 |
|---|---|---|
| Q1　境内差旅通用餐费标准 | 普通标准和适用范围 | 差旅管理制度 |
| Q2　项目特别批准的餐费上限 | 例外条件和例外金额 | 差旅管理制度、项目特批办法 |
| Q3　差旅报销提交期限 | 时间起点、天数及自然日或工作日 | 财务管理制度 |
| Q4　差旅报销所需凭证 | 发票与其他证明材料 | 报销操作手册 |

四个诉求不一定产生四条搜索。规划模型可以合并相近请求，同一来源也可以被查询多次。“三天合计”可在获得每日标准后计算，无须假设制度中写有三天总金额。实际搜索表达式见[第 9 节](#trace)。

### 4.3 怎样让选源更可靠

给知识源写明业务边界。例如，把“企业资料”具体写成“境内外差旅制度，含交通、住宿、餐费、特殊审批、报销期限及凭证要求”。这样规划模型更容易区分制度、财务流程和产品手册。

在请求的 `knowledgeSourceParams` 中，`alwaysQuerySource: true` 可要求规划器查询权威来源。设为 `false` 或省略此字段仍允许选中该源。普通 `minimal` 查询全部候选源。**只列出某个源的参数不会把查询范围限制到该源**，也不能用这个设置替代访问控制。

<a id="execution"></a>

## 5. 并行检索与用户权限

### 5.1 一轮规划可以启动多条搜索

以下时序图展示资料分布在两个来源时的调用关系。假设第二个来源是受保护的远程系统，并已配置用户授权。

```mermaid
sequenceDiagram
    participant A as 应用或 Agent
    participant K as 知识库
    participant P as 规划模型
    participant I as 差旅制度索引
    participant F as 远程财务系统
    A->>K: 问题、上下文和授权信息
    K->>P: 规划查询并选择知识源
    P-->>K: 子查询及目标源
    par 金额与例外
        K->>I: 搜索餐费标准和项目特批条款
        I-->>K: 权限范围内的制度片段
    and 时限与材料
        K->>F: 查询提交期限和所需凭证
        F-->>K: 当前用户有权查看的流程说明
    end
    K->>K: 语义重排、汇总和输出处理
    K-->>A: 返回内容及可选的引用和活动记录
```

外层 Agent 决定是否调用知识库，知识库在本次调用内决定如何执行检索。一次工具调用、一轮查询规划和一条底层搜索，三者数量可以完全不同。

### 5.2 应用调用权限与文档读取权限

对于使用 Microsoft Entra ID 的典型受保护查询，请区分两种身份。

| 请求头 | 代表谁 | 解决的问题 |
|---|---|---|
| `Authorization` | 获准调用 Search 的应用、托管身份或用户 | 本次调用是否可以执行 Retrieve？ |
| `x-ms-query-source-authorization` | 需要判断内容访问权的终端用户 | 当前用户可以读哪些受保护文档？ |

例如，普通员工与高管使用同一个 Agent 查询餐费标准。应用有权调用搜索服务，但高管专属制度只应进入获授权用户的结果。

- **索引型知识源**需要在摄取时保留相应的权限信息，或使用已正确配置权限字段的索引。查询时传入用户身份，由检索层执行权限匹配。缺失的权限元数据无法靠添加请求头补齐。
- **远程型知识源**通常由原系统根据用户身份执行授权。具体令牌和请求头因来源而异，例如 Work IQ 使用专用请求头。
- **业务筛选**用于控制检索内容，例如限定适用地区。对搜索索引知识源，请求级 `filterAddOn` 与已存储的 `baseFilter` 通过 AND 组合。内容筛选和文档授权各有用途。

建议用两位访问权限不同的测试用户核对证据和引用，确认受限内容在检索阶段就得到正确处理。详见[查询时权限执行](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-retrieve#enforce-permissions-at-query-time-preview)。

<a id="ranking"></a>

## 6. 从候选文档到有效证据

### 6.1 索引如何找到候选片段

| 检索方式 | 工作方式 | 适合的例子 |
|---|---|---|
| 全文检索 | 通常用 BM25 评估关键词匹配、词项稀有程度与文档长度 | “第 2 条”“项目特别批准”、制度编号 |
| 向量检索 | 比较问题向量与文档向量的相似度 | 用“吃饭能报多少”匹配“餐费报销上限” |
| 混合检索 | 同时执行全文与向量搜索，再融合排名 | 同时含有自然语言和精确业务术语的问题 |

知识库使用搜索索引时，向量字段还需要有效的查询向量化配置（Vectorizer）。缺少该配置时，向量字段会被忽略。远程平台可以采用自身的检索算法，下面的混合检索图只描述索引内部的典型路径。

```mermaid
flowchart TD
    Q["子查询：项目特批出差吃饭能报多少？"]
    Q --> T["BM25 全文检索"]
    Q --> V["查询向量化与向量检索"]
    T --> M["RRF 融合排名"]
    V --> M
    M --> S["L2 语义重排"]
    S --> E["优先保留适用条件和金额明确的片段"]
```

### 6.2 L1 初始排序与 RRF 排名融合

全文分数与向量相似度具有不同量纲。倒数排名融合（Reciprocal Rank Fusion，RRF）根据文档在各个列表中的**位置**计算贡献，再累加贡献。

```text
RRF(d) = Σ 1 / (k + rank_i(d))
```

其中 `rank_i(d)` 为文档 d 在第 i 个列表中的名次，从 1 开始。未出现在该列表的文档没有该项贡献。取示例常量 `k = 60`，得到以下结果。

| 候选片段 | 全文名次 | 向量名次 | RRF 得分（约） | 融合名次 |
|---|---:|---:|---:|---:|
| 普通境内差旅制度 | 1 | 4 | 0.03202 | 2 |
| 项目特批差旅制度 | 2 | 1 | 0.03252 | 1 |
| 境外差旅制度 | 5 | 3 | 0.03126 | 3 |

特批条款在两路搜索中都排得靠前，因此融合后排名第一。这里的 `k` 是融合公式中的常量，与向量搜索要取回的近邻数量无关。

### 6.3 L2 语义重排

语义排序器进一步比较子查询和候选文本。比如“境内餐费每天 120 元”与查询高度相关，但“项目特别批准的境内差旅每天 180 元”同时满足地区、费用类型和例外条件，更有助于回答本题。

常规语义排序每个子查询最多可重排前 50 个候选结果。L2 语义得分范围为 0～4，与 RRF 分数采用不同的量表。每个知识源可以单独设置 `rerankerThreshold`。阈值过高时，措辞不同但必要的凭证条款可能被过滤。应使用真实问题测量正确条款的保留率，再决定是否设置阈值。

### 6.4 三层判断回答三个不同的问题

| 层级 | 主要机制 | 关注点 |
|---|---|---|
| L1 | 全文、向量及混合查询中的 RRF | 哪些片段值得进一步阅读？ |
| L2 | Semantic Ranker | 哪些片段最符合这条子查询？ |
| L3 | `medium` 的 Semantic Classifier | 所有保留的证据合起来，能否覆盖整个问题？ |

<a id="effort"></a>

## 7. 什么时候需要第二轮检索

### 7.1 先选择检索深度

在知识库上设置默认值，或在单次 Retrieve 请求中用 `retrievalReasoningEffort.kind` 覆盖。建议显式指定，便于比较效果。

| 级别 | 查询如何产生 | 是否补查 | 典型用途 |
|---|---|---|---|
| `minimal`（普通配置） | 调用方给出意图，查询所有候选源 | 不做迭代补查 | 明确的单项查询，或外层已完成拆题 |
| `low` | 模型完成一轮规划和选源，可产生多条并行子查询 | 不做迭代补查 | 多轮对话、常规企业问答 |
| `medium` | 先规划检索，再评估证据充分性 | 最多补查一次，需所在区域支持 | 跨资料核对、例外条款、容易遗漏的多问句 |
| `auto`（预览） | 由服务根据输入与配置选择检索深度 | 视执行路径而定 | 简单与复杂问题混合的请求 |

### 7.2 以缺失的报销材料为例

假设第一轮只取回“特批每天 180 元”和“行程结束后 30 个自然日内提交”。提交期限已经明确，但“需要哪些材料”仍然没有证据。

1. **发现缺口。** 在 `medium` 下，语义分类器判断是否有足够上下文覆盖整个问题。L3 重新评分也使用 0～4 的量表。
2. **调整查询。** 规划器可以利用首轮结果细化或放宽范围，例如将“报销流程”改写成“境内差旅报销申请需附哪些发票及行程证明”。
3. **选择补查来源。** 可继续查询制度索引，也可以改查财务操作手册。
4. **合并两轮证据。** 若找到第 3 条，补齐发票与行程凭证。若仍找不到，应明确标出未获证实的部分。

`medium` 的第二轮有条件触发，最多重试一次。首轮已找到两条完整制度时可以直接结束。反过来，若数据源根本没有凭证要求，增加检索轮次也无法创造这条事实。

### 7.3 预览版的特殊行为

在 `2026-11-01-preview` 中，配置 Microsoft Retriever 1 后，不能直接套用普通 `minimal` 的规则。

- **Minimal** 在恰有一个完整语义意图时可以使用 Microsoft Retriever 1 规划。多个语义意图会跳过该规划，逐项执行普通 Minimal 后合并。
- **Auto** 需要一个 Microsoft Retriever 1 和一个受支持的外部规划模型。符合条件的单意图请求可以先快速判断置信度，再按需要升级到 Retriever 1 和外部模型的 Medium。多意图请求直接从外部模型的 Medium 开始。
- **答案生成**仍需要支持合成的外部模型。Microsoft Retriever 1 负责检索规划。

<a id="output"></a>

## 8. 合并结果与生成答案

### 8.1 哪些片段最终进入上下文

“差旅提交期限”和“报销凭证”可能同时命中第 3 条。系统汇总结果、去重并按预算裁剪。候选命中数、唯一文档数和最后的引用数可以不同。

| 设置 | 控制范围 | 诊断提示 |
|---|---|---|
| 源级 `rerankerThreshold` | 保留结果的相关性门槛 | 过高可能丢失关键例外 |
| 源级 `maxOutputDocuments` | 单个知识源的结果上限，正式版为 50～200 | 与顶层同名参数区分 |
| 顶层 `maxOutputDocuments` | 最终唯一文档上限，正式版为 1～200 | 不能据此推断引用数组长度 |
| `maxOutputSizeInTokens` | 检索证据的输出预算，正式版至少 5,000 | 不能用来指定最终答案的字数 |
| `maxRuntimeInSeconds` | 检索运行时间限制，正式版为 10～600 秒 | 超时后应检查是否存在部分结果 |

### 8.2 谁负责最后一段自然语言

| 输出模式 | 知识库交付什么 | 更适合的应用 |
|---|---|---|
| `extractiveData` | 经过筛选、可用于支撑回答的证据（Grounding Data） | 外层 Agent 还要调用审批、计算、天气等工具 |
| `answerSynthesis` | 由已配置的模型根据证据生成带引用的回答 | 独立问答页面、需要直接显示答案的应用 |

例如，`medium + extractiveData` 可以深入检索并把原文交给 Agent。普通 `minimal + answerSynthesis` 可以由调用方提供检索意图，再由知识库模型撰写答案。跳过模型规划不代表答案生成和其他处理也不使用模型。

在抽取模式下，`response[0].content[0].text` 通常是序列化的 JSON 字符串。解析后可能得到以下片段。

```json
[
  {
    "ref_id": "0",
    "title": "差旅制度第 2 条",
    "content": "境内差旅餐费每天最多报销 120 元；项目特别批准的境内差旅每天最多报销 180 元。"
  },
  {
    "ref_id": "1",
    "title": "差旅制度第 3 条",
    "content": "报销申请须在行程结束后 30 个自然日内提交，并附发票及行程凭证。"
  }
]
```

在合成模式下，同样的证据可以支撑下面的回答。

> 按你提供的项目特批条件，境内差旅餐费每天最多报销 **180 元**。如果三天都适用这一标准，合计上限为 **540 元**（180 × 3）。`[ref_id:0]`
>
> 请在行程结束后 **30 个自然日内**提交报销申请，并附上**发票及行程凭证**。`[ref_id:1]`

<a id="trace"></a>

## 9. 从答案追溯到原文和实际查询

### 9.1 一份可以对照阅读的响应

下例对应[第 3 节](#request)的 `low + answerSynthesis` 请求，为教学目的保留了两条搜索记录和两个引用。假设建索引时按条款切片，且源字段允许返回标题和正文。实际查询条数、活动顺序与返回字段以服务响应为准。

```json
{
  "response": [
    {
      "role": "assistant",
      "content": [
        {
          "type": "text",
          "text": "按特批标准每天最多报销 180 元，三天均适用时合计上限 540 元。[ref_id:0] 行程结束后 30 个自然日内须提交申请，并附发票及行程凭证。[ref_id:1]"
        }
      ]
    }
  ],
  "references": [
    {
      "type": "searchIndex",
      "id": "0",
      "activitySource": 1,
      "docKey": "travel-policy-002",
      "sourceData": {
        "title": "差旅制度第 2 条",
        "content": "境内差旅餐费每天最多报销 120 元；项目特别批准的境内差旅每天最多报销 180 元。"
      }
    },
    {
      "type": "searchIndex",
      "id": "1",
      "activitySource": 2,
      "docKey": "travel-policy-003",
      "sourceData": {
        "title": "差旅制度第 3 条",
        "content": "报销申请须在行程结束后 30 个自然日内提交，并附发票及行程凭证。"
      }
    }
  ],
  "activity": [
    {
      "type": "modelQueryPlanning",
      "id": 0,
      "inputTokens": 1250,
      "outputTokens": 180,
      "elapsedMs": 620
    },
    {
      "type": "searchIndex",
      "id": 1,
      "knowledgeSourceName": "travel-policy-ks",
      "count": 1,
      "elapsedMs": 183,
      "searchIndexArguments": {
        "search": "项目特别批准境内差旅餐费每日上限"
      }
    },
    {
      "type": "searchIndex",
      "id": 2,
      "knowledgeSourceName": "travel-policy-ks",
      "count": 1,
      "elapsedMs": 215,
      "searchIndexArguments": {
        "search": "差旅报销提交期限及所需凭证"
      }
    },
    {
      "type": "agenticReasoning",
      "id": 3,
      "retrievalReasoningEffort": { "kind": "low" },
      "reasoningTokens": 12500
    },
    {
      "type": "modelAnswerSynthesis",
      "id": 4,
      "inputTokens": 2200,
      "outputTokens": 160,
      "elapsedMs": 950
    }
  ]
}
```

### 9.2 如何核实“30 个自然日”

1. 在 `response` 中定位该结论，取出旁边的 `[ref_id:1]`。
2. 在 `references` 中按 `id == "1"` 找到来源，阅读 `sourceData.content`，核对起算点、数字与“自然日”三个要素。
3. 需要重新定位索引记录时，使用 `docKey = travel-policy-003`。引用编号只在当次响应内有意义。
4. 读取该引用的 `activitySource = 2`，在 `activity` 中按 `id == 2` 查到实际搜索词“差旅报销提交期限及所需凭证”。

```mermaid
flowchart LR
    A["答案引用 ref_id 1"] --> B["references 中 id 为 1 的记录"]
    B --> C["docKey 对应第 3 条"]
    B --> D["activitySource 为 2"]
    D --> E["activity 中 id 为 2 的查询"]
```

按标识符关联各项，避免把数组位置误当成编号。可选的 `citationUrl` 可能指向底层索引文档。若读者需要直接打开原始 PDF 或 SharePoint 页面，应在摄取时保留原始 URL，并让原系统校验访问权限。

### 9.3 如何开启诊断

| 请求开关 | 在哪里配置 | 返回内容 |
|---|---|---|
| `includeActivity` | 请求顶层 | 规划、搜索、模型调用等执行记录 |
| `includeReferences` | 各知识源参数 | 最终保留证据的来源标识 |
| `includeReferenceSourceData` | 各知识源参数 | 引用对应的源字段，需同时启用引用 |

`activity` 记录服务执行了哪些操作、搜索了哪些内容以及部分资源消耗。它不会展示模型的内部思维过程。调试时应限制可查看原文和查询记录的人员，尤其是涉及员工信息的系统。

<a id="operations"></a>

## 10. 延迟、成本与排查顺序

### 10.1 一次提问会调用几次模型

一个 Agent 经工具调用知识库时，可能先用模型决定调用哪个工具，知识库再用模型规划查询、合成答案，最后由 Agent 组织回复。这条路径有四个可能的生成式模型阶段。若知识库返回 `extractiveData`，可省去其中的知识库答案合成阶段。

| 观察位置 | 可以确认什么 |
|---|---|
| Agent Trace | 外层工具选择、工具调用次数与最终回复 |
| `modelQueryPlanning` | 规划模型的耗时和输入输出 Token |
| `searchIndex`、`azureBlob`、`web` 等 | 选中的知识源、可用的查询参数、耗时和结果数 |
| `agenticReasoning` | 实际检索深度及检索推理用量 |
| `modelWebSummarization` | 使用 Web 摘要时的模型用量 |
| `modelAnswerSynthesis` | 知识库答案合成的耗时及模型用量 |

还要分别考虑搜索服务基础资源、向量化、检索与语义重排、补查带来的额外处理，以及远程平台费用。不同环节的 Token 计量和价格可能不同，不能将所有 Token 直接按同一种模型单价计算。

### 10.2 为什么不能直接相加所有耗时

假设查询规划用时 600 毫秒，三条子查询分别用时 200、300、400 毫秒，额外汇总用时 100 毫秒，答案合成用时 1,200 毫秒。若三条查询同时启动、完全并行，估算如下。

```text
知识库合成答案 ≈ 600 + max(200, 300, 400) + 100 + 1,200 = 2,300 毫秒
知识库只返回证据 ≈ 600 + max(200, 300, 400) + 100 = 1,100 毫秒
```

这只估算知识库阶段。外部 Agent 生成最终答案仍需时间，网络、排队与补查也会延长端到端耗时。衡量用户体验时应记录从提问到收到可用回答的实际时间。

### 10.3 按症状定位问题

| 症状 | 先看什么 | 下一步 |
|---|---|---|
| 特批用户得到普通标准 120 元 | 实际查询词是否含“特批”，引用是否含例外条款 | 检查历史传递和文档切片，再判断是检索遗漏还是合成误读 |
| 有金额、没有材料 | `activity` 中有无凭证查询，`references` 中有无第 3 条 | 确认数据已索引，检查选源与裁剪，再对比 `medium` |
| 结果为空 | 数据是否存在、调用身份、筛选条件、阈值、警告 | 逐项核对，使用已知有权限的测试样本复现 |
| 证据正确，答案错误 | `response` 与 `sourceData` 的差异 | 调整答案指令，金额交给确定性的计算逻辑 |
| 请求返回 400 | API 版本、输入形式及参数范围 | 检查是否把 `messages` 用于普通 `minimal`，或混入预览字段 |
| 请求返回 206 | 各源的 `error`、`warning` 及超时情况 | 确认缺少哪些来源，避免把部分结果当作完整结论 |
| 延迟高或费用增加 | 各阶段 `elapsedMs`、子查询数和模型用量 | 分离慢来源、重复合成和补查的影响，再调整配置 |

<a id="practice"></a>

## 11. 差旅 Agent 的接入与验证

### 11.1 推荐的职责划分

| 任务 | 建议负责人 |
|---|---|
| 识别目的地、天数和用户诉求 | Agent 和应用的对话管理逻辑 |
| 检索餐费规则、例外、期限和材料 | Foundry IQ 知识库 |
| 确认该项目是否获批 | 获授权的审批系统 |
| 计算费用上限 | 计算工具或业务代码 |
| 查询天气、读取用户偏好 | 相应的天气工具和记忆服务 |
| 整合信息、展示引用和未确认条件 | Agent |

多工具 Agent 可先测试 `low + extractiveData`，让知识库提供证据，Agent 结合其他工具统一作答。独立问答页面可先测试[第 3 节](#request)的 `low + answerSynthesis`。这些是评估起点，最终选择取决于实际证据覆盖率、延迟与成本。

### 11.2 用同一份制度做对照实验

先用[教学制度](./travel-policy.txt)建立测试知识源，记录每次查询的输入、实际子查询、返回条款、延迟和用量。比较配置时保持知识源、用户身份和问题一致，每次只改变一个待观察的变量。

| 测试问题或动作 | 预期结果 | 验证目标 |
|---|---|---|
| 普通境内出差，每天餐费最多多少？ | 120 元 | 能匹配一般规则 |
| 项目特别批准，境内出差三天每天和合计上限多少？ | 每天 180 元，三天均适用时 540 元 | 能识别例外并正确计算 |
| 先说明“特批、深圳、三天”，再追问“那餐费上限呢？” | 在传入相关历史后能沿用特批条件 | 能正确利用上下文 |
| 报销期限是 30 个工作日吗？需要哪些材料？ | 说明为行程结束后 30 个自然日内，附发票及行程凭证 | 能纠正错误前提、覆盖多个诉求 |
| 深圳酒店每晚最高可以报多少？ | 说明当前两条制度未提供住宿标准 | 缺少证据时避免猜测 |
| 保持 `low`，只切换两种输出模式 | 一次得到原文，一次得到带引用的回答 | 区分检索质量与答案合成质量 |
| 保持输出模式，用完整问题对比 `low` 与 `medium` | 核对第 2、3 条是否齐全，观察是否发生补查 | 判断额外检索能否改善覆盖率 |

试验时，若两种推理级别都找齐了条款，`medium` 没有触发第二轮也是合理结果。**验收重点是答案能否逐项回到有权访问的证据，以及计算和条件是否正确。**

<a id="references"></a>

## 12. 微软官方参考资料

| 主题 | 文档 |
|---|---|
| 整体架构 | [Agentic Retrieval Overview](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-overview) |
| 知识源与数据位置 | [Knowledge Sources Overview](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-overview) |
| 知识库创建与模型配置 | [Create a Knowledge Base](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-create-knowledge-base) |
| REST、SDK、MCP、权限与诊断 | [Query a Knowledge Base](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-retrieve) |
| 检索级别与迭代机制 | [Set Retrieval Reasoning Effort](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-set-retrieval-reasoning-effort) |
| 混合检索排序 | [Hybrid Search Scoring with RRF](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking) |
| 答案合成与引用格式 | [Enable Answer Synthesis](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-answer-synthesis) |
| 预览版检索规划 | [Use Microsoft Retriever 1](https://learn.microsoft.com/en-us/azure/search/agentic-retrieval-how-to-use-microsoft-retriever) |
