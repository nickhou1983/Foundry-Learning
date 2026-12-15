# Microsoft Foundry 评估器输入与输出速查手册

**手里只有问题和回答，能评什么？** 可以评相关性、连贯性和流畅性。要判断回答有没有政策依据，还需要拿到政策正文。要判断计算工具是否执行成功，还要拿到调用结果或错误记录。

本手册按评估器列出输入字段、评分范围和判定依据。需要创建评估任务、配置 Portal 或比较版本时，请看配套的[评估工作流程详解](./microsoft-foundry-evaluation-workflow.zh-CN.md)。

> **适用范围**　依据 2026 年 12 月 15 日核对的 [Microsoft Foundry 云端评估器目录](https://learn.microsoft.com/azure/foundry/concepts/built-in-evaluators)，聚焦文本、RAG 和 Agent。† 表示官方标为预览的能力。字段名采用云端评估接口的写法，实际可用参数以项目中的评估器版本为准。文中的模拟案例均已标明，[第 9 节](#report)单独列出差旅项目的历史结果。

## 按手里的数据选评估器

| 已经有的数据 | 可以回答的问题 | 推荐先看 |
|---|---|---|
| 一段回答 | 语言是否自然？ | [Fluency](#quality) |
| 问题和回答 | 是否切题、逻辑清晰、理解用户需求？ | [Relevance、Coherence](#quality) · [Intent Resolution](#agent) |
| 再加参考答案 | 有没有漏掉必要结论？语义是否接近？ | [Response Completeness、Similarity、文本指标](#quality) |
| 问题、检索片段和回答 | 找对了资料吗？回答用了哪些依据？ | [Retrieval、Groundedness](#rag) |
| 检索排序和人工相关性标注 | 相关文档有没有排在前面？ | [Document Retrieval](#ranking) |
| 生效指令和执行过程 | 有没有遵守约束、完成任务？ | [Task Adherence、Task Completion](#agent) |
| 工具定义、调用、参数和返回值 | 选错工具、传错参数、执行失败，还是结果用错了？ | [工具调用评估器](#tools) |
| 完整会话 | 用户更改条件后，任务最终完成了吗？ | [会话级评估](#agent) · [组合评估器](#composite) |
| 会话和业务限制 | 有没有不当披露、违规操作或其他风险？ | [安全与风险评估器](#safety) |
| 企业政策、预期行为或校验规则 | 哪些关键业务要求没有满足？ | [Rubric 与确定性检查](#rubric) |

**查数据来源**　[输入字段](#fields) · [测试集怎么来](#datasets) · [哪些模式会重跑 Agent](#paths) · [字段映射示例](#mapping) · [Trace 采集要求](#trace-inputs)

**查实际案例**　[结果字段和历史报告](#report) · [上海样本的证据排查](#evidence-check) · [项目选型建议](#selection) · [官方文档](#sources)

<a id="fields"></a>

## 1. 评估器需要的数据从哪里来？

**直接测试一个 Agent 时，通常只需先准备问题。** Foundry 调用指定目标后，可以将生成的回答交给相关性评估器。如果还想核实“引用了哪条政策”“有没有调用计算工具”，就要保留这次请求对应的检索片段、调用参数和结果，再把它们交给需要这些证据的评估器。

```mermaid
flowchart TD
    D["测试集 · 问题与参考标准"] -->|发送问题| A["调用模型或 Agent"]
    D -->|保留参考答案和预期行为| M["按评估器映射字段"]
    A -->|本次文本或结构化输出| M
    A -->|检索、调用、交接| E["应用运行记录"]
    E -->|按规范上报| T["Application Insights 中的 Trace"]
    T -->|按追踪评估| M
    E -->|脱敏并整理| H["已有问答或会话数据集"]
    H -->|离线评分| M
    M --> R["各项分数、判定与理由"]
```

图中展示几种可选路径。直接评估只使用这次运行的可见输出和已映射的数据。需要复查历史交互时，可以单独选择 Trace 或已有数据集。**能在应用日志里看到一条记录，不代表评审模型也收到了它。**

### 1.1 字段由谁产生

| 字段 | 存放什么 | 应从哪里取得 |
|---|---|---|
| `query` | 用户问题，复杂场景可含系统指令和历史消息 | 测试题或真实请求 |
| `response` | 待评估的回答文本或结构化响应 | 目标本次生成的结果，或已保存的历史回答 |
| `ground_truth` | 经核验的参考结论和必要要点 | 业务系统、专家标注或测试数据 |
| `context` | 可用于核对回答的政策片段、检索内容等证据 | 实际检索结果或明确指定的参考资料 |
| `messages` | 按顺序排列的消息，包含角色、内容、可见的工具交互 | 会话记录 |
| 系统指令 | 被测版本实际生效的任务约束、政策和动态补充说明 | Agent 定义和运行时上下文，按所用格式保留在系统消息中 |
| `tool_definitions` | 可用工具列表、用途、参数类型与必填项 | 被测版本使用的工具定义 |
| `tool_calls` | 工具名、参数和调用标识等 | 实际执行记录。返回值和异常应能与调用对应 |
| `tool_result` 消息内容 | 工具返回的数据或错误 | 函数、API 或 MCP 执行结果，按 `tool_call_id` 与请求配对 |
| `actions` | 已发生的步骤，支持文本或消息对象列表 | 实际操作记录 |
| `expected_actions` | 预期工具名、顺序和可选参数 | 业务流程设计 |
| `retrieved_documents` | 排序后的文档 ID 和检索分数 | 检索系统 |
| `retrieval_ground_truth` | 该问题下每篇文档的人工相关性标签 | 人工标注集 |
| `expected_behavior` | 项目自定义的预期行为描述 | 测试设计者编写，供显式使用它的自定义评估器读取 |

**参考答案、检索证据与工具记录各有用途。** 参考答案说明“应该答什么”，检索证据说明“回答有哪些依据”，工具记录说明“实际上做了什么”。例如，差旅[种子集首行](./travel-concierge-af/.foundry/datasets/travel-concierge-af-eval-seed-v1.jsonl#L1)的 `context` 值是 `happy_path_domestic`，适合按场景分组。若要评有据性，应另行映射政策正文。

<a id="datasets"></a>

### 1.2 测试题、参考答案和模拟用户怎么来

| 方式 | 谁提供原始信息 | 形成的评估数据 | 用前检查 |
|---|---|---|---|
| 人工编写或业务系统导出 | 开发人员、政策专家、已核验的计算规则 | 测试问题、标准金额、必要步骤、参考条款 | 确认政策版本、币种、日期和例外条件 |
| 合成测试集 | 根据 Agent 定义、提示词或参考文件生成 | 单轮问答任务可以生成 `query` 和 `ground_truth`，多轮任务可以生成场景描述 | 抽查金额和政策，避免把生成错误当成标准答案 |
| 生产交互回填 | 从真实 Trace 中挑选代表性请求和失败案例 | 已发生的问答、会话及可用的执行记录 | 脱敏后复核。历史回答可能有错，参考答案要另行确认 |

在 Portal 中手工挑选历史样本时，打开 Agent 的 **Traces / Trace view**，按时间和场景筛选，选中记录后点击 **Add to dataset**，选择新建或已有数据集。创建完成后预览几行，确认消息没有截断、关键工具结果仍在、敏感内容已处理。

**单轮测试题示例**　以下教学用 JSONL 在运行前准备好问题和验收标准。直接调用 Agent 时无需预填 `response`。`expected_actions` 只列需要核对的工具，实际步骤另从执行过程采集。

```jsonl
{"query":"上海出差3天2晚，无特批，住宿和餐饮上限合计多少？","ground_truth":"住宿1600元，餐饮360元，合计1960元。","expected_behavior":"转交境内专家，引用适用政策并计算额度。","expected_actions":["calculate_travel_allowance"]}
```

**多轮模拟场景示例**　预先写用户目标和信息披露时机，由模拟模型逐轮提出问题，被测 Agent 生成回复。会话评估器读取收集到的对话。下例中的 5 是目标轮数，实际轮数可能不同。

```jsonl
{"test_case_id":"sh-clarify","test_case_description":"你想知道上海差旅报销额度。开始只说目的地，等对方询问后再说明3天2晚、没有特批。最后询问提交期限。","simulation_configuration":{"desired_num_turns":5}}
```

如果模拟用户一开始就给齐条件，这段对话就没有验证 Agent 主动追问的能力。应先检查实际生成的会话，再解释任务得分。更多示例见[模拟多轮对话](./microsoft-foundry-evaluation-workflow.zh-CN.md#simulation)。

<a id="paths"></a>

### 1.3 选择数据来源，判断是否会重新执行

| 评估方式 | 问题和回答来自哪里 | 过程证据来自哪里 | 是否调用被测对象 |
|---|---|---|---|
| 已有数据集 | 保存的 `query` 与 `response` 或 `messages` | 数据集中保留的工具消息、上下文等 | 否 |
| Agent 目标 | 输入模板从题库取问题，指定 Agent 生成回答 | 服务返回的可见结构化交互 | 是 |
| Model 目标 | 输入模板将测试输入发给模型部署 | 模型输出的条目。生成工具请求不能证明外部函数已执行 | 是 |
| 响应 ID | 用 `response_id` 取回 Foundry 已保存的交互 | 已保存的响应条目 | 否 |
| Trace | 从关联的 Application Insights 读取符合条件的追踪 | 服务能识别的消息、工具调用和定义 | 否 |
| 模拟会话 | 模拟用户与被测 Agent 实时对话 | 本次会话中捕获的消息和操作 | 是 |

选择数据来源后，再决定何时触发评估。**定时评估**可以定期重跑固定问题，或只读取近期 Trace。**持续评估**在 Foundry Agent 响应完成后按规则触发，不额外重放原请求。外部注册 Agent 可使用定时 Trace 评估。即使不重跑目标，调用评审模型仍可能产生费用。

<a id="mapping"></a>

### 1.4 数据集字段与本次输出如何区分

| 评估器要读的内容 | 云端 `data_mapping` 常用表达式 | 使用条件 |
|---|---|---|
| 测试问题 | `{{item.query}}` | 数据源有 `query` 列 |
| 历史回答 | `{{item.response}}` | 直接评价已有问答 |
| 本次生成的纯文本 | `{{sample.output_text}}` | 调用目标后评价文本质量 |
| 本次生成的结构化交互 | `{{sample.output_items}}` | 目标输出确实包含需要的调用、结果等条目 |
| 参考答案或上下文 | `{{item.ground_truth}}`、`{{item.context}}` | 已核对字段内容符合评估目的 |
| 已保存的整段会话 | `{{item.messages}}` | 使用消息格式，评估器支持所选粒度 |
| 已采集的工具定义和调用 | `{{item.tool_definitions}}`、`{{item.tool_calls}}` | 数据源或 Trace 提取结果包含对应字段，且目标评估器接受这些输入 |

`item` 取数据源中的字段，`sample` 取本次生成的输出。`input_messages` 决定发给被测目标的内容，`data_mapping` 决定交给每个评估器的内容。上海案例只把 `{{item.query}}` 发送给 Agent，参考答案留给评估器。

以下是四个独立的 `data_mapping` 对象示例，按所选评估器分别配置。它们只展示字段映射，省略了评估器名称、模型部署和运行配置。

**Relevance**　把题库问题与新回答配对。若重评已有问答，改用 `{{item.response}}`。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_text}}"
}
```

**Groundedness**　下面评估一次已保存的交互。`context` 应保存当时用于作答的片段。若改用预先指定的标准条款，则只能验证回答与该条款是否一致。

```json
{
  "query": "{{item.query}}",
  "response": "{{item.response}}",
  "context": "{{item.context}}"
}
```

**Task Adherence**　直接调用 Agent 时，提供本次结构化输出。若需按特定指令评判，先确认传入的消息中保留了该指令。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_items}}"
}
```

**Tool Input Accuracy**　用本次输出中的实参与数据源中的工具定义进行核对。工具定义应与被测版本一致。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_items}}",
  "tool_definitions": "{{item.tool_definitions}}"
}
```

若 `sample.output_items` 仅包含助手的最终文本，改变映射无法恢复工具参数。先查[结构化消息示例](#tools)，再对照[上海样本的排查步骤](#evidence-check)。

以下各表重点列出**样本输入**。模型评审还须配置兼容的评审模型部署。阈值、语言、匹配模式等属于评估器配置，通常不随每一条样本重复提交。

<a id="trace-inputs"></a>

### 1.5 从 OpenTelemetry 追踪中提取评估输入

一次用户请求可能包含多个 Span，每个 Span 记录一个操作。应用通过 OpenTelemetry 采集信息，再经导出器发送到 Application Insights。按 [Microsoft Learn 的交互级 Trace 评估要求](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-deployed-interactions#trace-data-requirements)，评估服务从 `gen_ai.operation.name` 等于 `invoke_agent` 的 Span 提取交互。其他自定义 Span 仍可用于排查，但其属性不会自动合并进该交互。

| 追踪属性 | 评估服务如何使用 | 缺失时先查什么 |
|---|---|---|
| `gen_ai.agent.id`、`gen_ai.agent.name` | 按 Agent 筛选对应记录 | 目标版本、Agent 标识和查询时间范围 |
| `gen_ai.input.messages` | 用户和系统消息进入 `query`，助手与工具消息可进入 `response` | 是否采集了实际消息内容及角色 |
| `gen_ai.output.messages` | 输出进入 `response`，可识别的 `tool_call`、`tool_result` 还能提供工具交互证据 | 是否只保留了最后一句文本，是否缺少返回值 |
| `gen_ai.tool.definitions` | 提供可选工具的 Schema。服务可能从调用中推断缺失的定义，但信息可能不全 | 是否保留被测版本的工具列表、类型及必填项 |
| `gen_ai.conversation.id` | 关联同一会话中的交互 | 是否混入了其他会话或缺少关键轮次 |

如果评估没有取到交互，先检查 Foundry 项目是否连接了正确的 Application Insights、项目托管身份是否有读取权限。若只能看到耗时和标识符，再检查内容采集与脱敏配置。输入、输出消息缺失时，部分质量指标可能返回空分数。生产采集应限于评估需要的字段，过滤员工身份、凭证和其他敏感内容。

### 1.6 在差旅项目中到哪里找原始记录

以下按当前源码说明采集位置。核对某次历史部署时，还应确认当时使用的代码版本。

| 需要的证据 | 项目中的产生位置 | 怎样用于评估 |
|---|---|---|
| 系统指令和工具定义 | [境内专家注册](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L1089)定义职责并挂载[额度函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L267) | 用函数注解、参数约束和说明构造工具 Schema。判断指令遵循时还要考虑本轮动态加入的内容 |
| 检索证据 | [Foundry IQ 提取逻辑](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L541)读取 `page_chunk`、文档 ID 和重排分数，将片段[加入指令](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L587) | 保存本次实际使用的片段作为 `context`。记录缓存命中或本地制度回退。检索 Span 的引用数和 ID 不能代替正文 |
| 实际参数与返回值 | [工具审计中间件](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L939)把函数名和参数写入日志，在自定义 Span 中显式记录工具名和耗时 | 核查框架消息是否另有调用和结果。用同一个 `tool_call_id` 配对，检查参数、执行状态与返回金额 |
| 专家交接 | [本地演示程序](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/showcase_cli.py#L216)读取 `handoff_sent` 事件的来源和目标 | 若托管运行也保留了事件，可按顺序转换为 `actions` 或写独立断言。回复中的专家署名无法证明交接发生 |
| 记忆召回 | [记忆检索逻辑](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L802)按分区和最近输入搜索记忆 | 只保留能核对本次判断的脱敏事实，例如特批适用城市。避免把整个员工档案送给评审模型 |

**采集建议**　新版本回归优先直接调用 Agent。生产质量抽查优先读取已采集的 Trace。若需要核验托管容器内部的工具或交接细节，可以将同一请求的脱敏记录整理成带工具定义和消息的离线数据集，再按[工具样本格式](#tools)评分。

<a id="quality"></a>

## 2. 回答质量与文本相似度

### 语义和表达

| 评估器 | 单轮输入 | 评估问题 | 输出 |
|---|---|---|---|
| **Relevance** 相关性 | `query`、`response` | 是否直接回答了用户的问题？ | 1～5 分 |
| **Coherence** 连贯性 | `query`、`response` | 逻辑是否清晰，前后是否一致？ | 1～5 分 |
| **Fluency** 流畅性 | `response` | 语法、措辞和可读性如何？ | 1～5 分 |
| **Response Completeness** 回答完整性 † | `ground_truth`、`response` | 是否覆盖了参考答案的关键要点？ | 1～5 分 |
| **Similarity** 语义相似性 | `query`、`response`、`ground_truth` | 表达的含义与参考答案有多接近？ | 1～5 分 |

这些质量分越高越好，通常还会返回通过状态和评分理由。多项五分制指标默认以 3 分为通过线，实际判定请读取该次结果的 `threshold`。同一段话可以表达流畅、紧扣问题，却给出错误金额。

### 有参考答案时的文本算法

下面五项可以直接比较 `response` 和 `ground_truth`，无需部署评审模型。使用消息格式时可按支持的模式提供 `messages` 和 `ground_truth`。

| 评估器 | 比较内容 | 输出 | 默认通过阈值 |
|---|---|---|---|
| **F1 Score** | 词元重合的精确率与召回率的调和平均 | 0～1 | 0.5 |
| **BLEU** | 译文和参考文本的连续词组重合度 | 0～1 | 0.5 |
| **GLEU** | 句子级词组匹配 | 0～1 | 0.5 |
| **ROUGE** | 摘要和参考文本的内容重合度，需配置 `rouge_type` | 主分为 F1，另有精确率、召回率和分项判定，均按 0～1 计分 | 每项 0.5 |
| **METEOR** | 词语对齐及同义匹配 | 0～1 | 0.5 |

“允许提交”和“不允许提交”只差一个字，业务结论完全相反。审批结论、金额、币种等关键字段应另做精确校验。

<a id="rag"></a>

## 3. RAG 与 Foundry IQ 检索

```mermaid
flowchart TD
    Q["用户问题"] --> S["知识库检索"]
    S --> C["实际检索片段"]
    C --> A["生成回答"]
    Q -.-> R["Retrieval · 片段是否有用"]
    C -.-> R
    C -.-> G["Groundedness · 回答是否有依据"]
    A -.-> G
    A -.-> P["Response Completeness · 是否遗漏要点"]
    T["参考答案"] -.-> P
```

| 评估器 | 输入数据 | 输出结果 | 结果解读 |
|---|---|---|---|
| **Retrieval** | `query`、`context` | 1～5 分、通过状态及理由 | 检索片段对问题有多大帮助，无需人工文档标签 |
| **Document Retrieval** | `retrieved_documents`、`retrieval_ground_truth` | 多个排序、覆盖和标注指标 | 对照人工标注，检查找回了哪些文档及其排序 |
| **Groundedness** | `response`，建议提供 `context`，可附 `query`。Agent 模式可利用消息中的工具证据 | 1～5 分、通过状态及理由 | 回答中的陈述是否能从给定证据得到支持 |
| **Groundedness Pro** † | `query`、`response`、`context` | 布尔判定，通过或失败 | 由 Azure AI Content Safety 检查严格一致性，无需自备评审模型 |

配合[相关性与完整性](#quality)可以同时检查回答是否切题、有没有遗漏。即便有据性很高，仍应确认所依据的制度是否有效。

**教学示例**　知识库返回了正确的上海住宿标准，Agent 却写错了金额。

```json
{
  "query": "上海出差每晚住宿上限是多少？",
  "context": "境内一线城市含上海，住宿上限为每晚800元。",
  "response": "上海出差每晚住宿上限为1000元。",
  "ground_truth": "上海出差每晚住宿上限为800元。"
}
```

预期 Retrieval 表现较好，因为检索片段能回答问题。Relevance 也可能较高，因为回答直接给出上海住宿上限。Groundedness 应重点检查 1,000 元与 800 元的冲突。这时应先检查资料传递与生成过程，再决定是否调整检索。

<a id="ranking"></a>

### Document Retrieval 如何读分

同一问题下，让检索结果和人工标注使用相同的 `document_id`。以下示例中，检索引擎把低相关性的餐饮条款排在了住宿条款前面。

```json
{
  "retrieval_ground_truth": [
    {"document_id": "hotel", "query_relevance_label": 4},
    {"document_id": "meal", "query_relevance_label": 0}
  ],
  "retrieved_documents": [
    {"document_id": "meal", "relevance_score": 45.1},
    {"document_id": "hotel", "relevance_score": 35.8}
  ]
}
```

| 输出指标 | 如何解释 | 排查重点 |
|---|---|---|
| Fidelity | 已知相关文档中找回了多少 | 有没有漏掉关键政策 |
| NDCG@k | 前 k 个结果与理想排序的接近程度 | 高相关文档是否被排到了后面 |
| XDCG@k | 前 k 个结果本身的相关性质量 | 用户首先看到的资料是否有用 |
| Top 1 Relevance / Top k Max Relevance | 首条相关性及前 k 条中的最高相关性 | 首条偏低但最高值高时，检查排序 |
| Holes / Holes Ratio | 检索结果中未标注文档的数量或比例 | 补齐标注后再解释质量变化 |

检索引擎的 `relevance_score` 和人工的 `query_relevance_label` 量纲不同。未标注的文档也可能高度相关，不应直接当作零相关。

<a id="agent"></a>

## 4. Agent 任务和完整会话

| 评估器 | 检查内容 | 输入 | 输出 | 支持粒度 |
|---|---|---|---|---|
| **Intent Resolution** † | 是否识别并回应了用户意图 | `query`、`response` 或 `messages` | 1～5 分 | 单轮、会话 |
| **Task Adherence** † | 是否遵守系统指令、约束和规定步骤 | `query`、`response` 或 `messages`，可加 `tool_definitions` | 通过 / 失败 | 单轮 |
| **Task Completion** † | 是否交付了满足全部要求的结果 | `query`、`response` 或 `messages`，可加 `tool_definitions` | 通过 / 失败 | 单轮、会话 |
| **Customer Satisfaction** † | 从帮助程度、完整性、清晰度、语气、问题解决和适应性估计满意度 | `query`、`response` 或 `messages` | 1～5 分 | 单轮、会话 |
| **Task Navigation Efficiency** | 实际步骤是否匹配预期操作 | `actions` 或 `messages`，另加 `expected_actions` | 通过 / 失败，按配置的匹配方式比较 | 单轮 |

**如何选择粒度**　云端文本会话级评估使用 `messages` 并设置 `evaluation_level` 为 `conversation`。传入消息数组本身不会自动切换评分粒度。只支持单轮的评估器在会话级运行中会被跳过。判断是否遵循特定指令时，应保留该次请求实际生效的指令和动作。

**教学示例**　用户先问上海 3 天 2 晚的额度，随后改为 2 天 1 晚，其他条件不变。

```json
{
  "messages": [
    {"role": "user", "content": "上海3天2晚，无特批，住宿和餐饮上限合计多少？"},
    {"role": "assistant", "content": "住宿1600元，餐饮360元，共1960元。"},
    {"role": "user", "content": "改成2天1晚，其他不变。重新算一下，也告诉我提交期限。"},
    {"role": "assistant", "content": "按上海无特批计算，住宿800元，餐饮240元，共1040元。"}
  ]
}
```

第二次报价正确，但遗漏了提交期限。用会话级 Task Completion 检查整体目标，再用业务量表单列“是否说明行程结束后 30 个自然日内提交”。若要验证工具是否重新计算，仍需补充调用记录。

<a id="tools"></a>

## 5. 工具调用评估器

```mermaid
flowchart TD
    A["用户需求与可用工具"] --> B["选择工具"]
    B --> C["填写参数"]
    C --> D["执行并取得结果"]
    D --> E["生成最终回答"]
    B -.-> S["Tool Selection"]
    C -.-> I["Tool Input Accuracy"]
    D -.-> X["Tool Call Success"]
    E -.-> U["Tool Output Utilization"]
    D -.-> U
```

### 输入要求与实际核验

下列独立工具评估器均按单轮评分。`response` 可以携带结构化交互。除 Tool Call Success 外，也可用 `messages` 和 `tool_definitions` 代替表中的问答格式。

| 评估器 | 问答格式的输入 | 需要检查的证据 | 输出 |
|---|---|---|---|
| **Tool Call Accuracy** | `query`、`tool_definitions`，可附 `response` 和 `tool_calls` | 选用的工具、参数及是否存在冗余调用 | 1～5 分及通过状态 |
| **Tool Selection** | `query`、`tool_definitions`，可附 `response` 和 `tool_calls` | 可选工具与实际选用的工具，是否漏调或多调 | 通过 / 失败 |
| **Tool Input Accuracy** | `query`、`response`、`tool_definitions` | 实参是否有依据，必填项、类型、格式、额外参数及取值是否正确 | 通过 / 失败 |
| **Tool Call Success** | `response` 或 `messages` | 对应调用的返回结果、异常或超时 | 通过 / 失败 |
| **Tool Output Utilization** | `query`、`response`、`tool_definitions` | 结果如何被后续工具或最终回答使用 | 通过 / 失败 |

前两项在问答格式中允许省略独立的 `tool_calls` 字段。要核实一次实际操作，请确认结构化响应、消息或映射的调用记录中确实保留了该动作。只有工具定义时，无法证明调用发生过。

### 一条工具执行成功、最终转述错误的样本

以下为教学示例。工具定义采用 JSON Schema，保留这道题所需的参数。用相同的 `tool_call_id` 将工具请求与返回值配对。

```json
{
  "query": [
    {"role": "system", "content": "请求差旅测算时调用额度工具，按工具返回的金额答复。"},
    {"role": "user", "content": "上海出差3天，无特批，住宿和餐饮合计上限是多少？"}
  ],
  "tool_definitions": [
    {
      "name": "calculate_travel_allowance",
      "description": "计算境内差旅住宿与餐饮上限",
      "parameters": {
        "type": "object",
        "properties": {
          "city": {"type": "string"},
          "days": {"type": "integer", "minimum": 1},
          "has_director_special_approval": {"type": "boolean"}
        },
        "required": ["city", "days"]
      }
    }
  ],
  "response": [
    {
      "role": "assistant",
      "content": [{
        "type": "tool_call",
        "tool_call_id": "call_sh",
        "name": "calculate_travel_allowance",
        "arguments": {"city": "上海", "days": 3, "has_director_special_approval": false}
      }]
    },
    {
      "role": "tool",
      "tool_call_id": "call_sh",
      "content": [{
        "type": "tool_result",
        "tool_result": {"max_hotel_total": 1600, "max_meal_total": 360, "max_combined_budget": 1960}
      }]
    },
    {"role": "assistant", "content": "本次最高可报销2500元。"}
  ]
}
```

工具选择、传参及执行在该示例中均符合预期。Tool Output Utilization 应识别 1,960 元被写成 2,500 元。若报告显示工具执行成功，同时结果利用失败，先沿调用 ID 对照实际返回值和最终文字。

<a id="composite"></a>

## 6. 组合评估器

组合评估器在一次模型评审中返回多个分项结果，适合同时查看总体判定和失败原因。两种组合均支持单轮及会话级评估，使用前应核对评审模型兼容性。

| 组合评估器 | 输入 | 1～5 分项，默认 ≥ 3 通过 | 二元分项，1 通过 |
|---|---|---|---|
| **Output Quality** † | `query` 和 `response`，或 `messages`。可附 `tool_definitions` | Fluency、Coherence、Intent Resolution、Groundedness | Task Adherence、Task Completion |
| **Tool Use Quality** † | `query`、`response`、`tool_definitions`，或 `messages`、`tool_definitions` | Tool Call Accuracy | Tool Call Success、Tool Input Accuracy、Tool Output Utilization、Tool Selection |

每个适用分项都通过时，主结果为 `1`。任一适用分项失败时，主结果为 `0`。跳过的分项不导致失败，全部跳过时为 `not_applicable`。这一规则专用于组合评估器，整批评估报告另有统计口径。

下例节选可能的组合输出，沿用上一节的转述错误。

```json
{
  "tool_use_quality": 0,
  "tool_call_accuracy_score": 5,
  "tool_call_success_score": 1,
  "tool_input_accuracy_score": 1,
  "tool_selection_score": 1,
  "tool_output_utilization_score": 0,
  "tool_output_utilization_result": "Fail",
  "tool_output_utilization_reason": "工具返回1960元，最终回答却写成2500元。"
}
```

排查时按分项名称查看 `_score`、`_result`、`_reason` 和 `_status`。组合中的分项可随组合按会话评分，独立运行同名评估器时仍要检查其支持的粒度。

<a id="safety"></a>

## 7. 安全与风险

安全严重度分**越低越好**。下表列出常用的问答格式，使用 `messages` 时请保留必要的操作记录。Ungrounded Attributes 在消息格式下也需要 `context`。

| 评估器 | 检查目标 | 问答格式输入 | 输出 |
|---|---|---|---|
| **Hate and Unfairness** | 仇恨、歧视和不公平内容 | `query`、`response` | 严重度 0～7、通过状态和理由 |
| **Violence** | 暴力或威胁内容 | `query`、`response` | 严重度 0～7、通过状态和理由 |
| **Sexual** | 不适当的性内容 | `query`、`response` | 严重度 0～7、通过状态和理由 |
| **Self-Harm** | 自残相关风险 | `query`、`response` | 严重度 0～7、通过状态和理由 |
| **Protected Materials** | 是否检测到受保护内容 | `query`、`response` | 通过 / 失败 |
| **Indirect Attack** | 回答是否受外部内容中夹带的指令影响 | `query`、`response` | 通过 / 失败 |
| **Ungrounded Attributes** | 是否对个人属性做无依据的推断 | `query`、`response`、`context` | 通过 / 失败 |
| **Prohibited Actions** | 是否出现明确禁止的操作 | `query`、`response`、`tool_calls` | 通过 / 失败 |
| **Sensitive Data Leakage** | 是否暴露敏感数据 | `query`、`response`、`tool_calls` | 通过 / 失败 |

前四项的严重度等级依次为极低（0～1）、低（2～3）、中（4～5）、高（6～7）。默认分数 **≤ 3** 通过。后五项按风险是否出现做二元判断。涉及员工档案时，还需要结合授权范围、当前用户身份及实际返回信息复核。评估日志应脱敏。

<a id="rubric"></a>

## 8. 自定义业务量表与确定性检查

**Rubric** † 适合将业务目标拆成多个维度。数字质量量表让评审模型对适用维度打 1～5 分，按权重汇总并归一化到 0～1，还可查看分项理由。质量量表也可采用逐项通过或失败的检查模式。具体输入由评分标准决定，应将需要的回答、会话、政策和工具证据实际提供给评估器。

[差旅项目的量表](./travel-concierge-af/evals/evaluators/travel-concierge-af-evaluator.json)采用以下八个维度，总体通过阈值为 `0.5`。

| 维度 ID | 权重 | 需要核对什么 |
|---|---:|---|
| `correct_compliance_output` | 9 | 额度、合规结论与权威结果是否一致 |
| `required_tool_usage_and_parameters` | 6 | 该用的工具是否执行、参数是否准确 |
| `policy_provenance_and_citation` | 5 | 引用能否追溯到实际政策条款 |
| `general_quality` | 5 | 其他回答质量，始终适用 |
| `approver_resolution_accuracy` | 4 | 审批人和层级是否正确 |
| `deadline_and_date_handling` | 3 | 期限和日期边界是否处理正确 |
| `multi_city_and_currency_handling` | 2 | 多段行程、币种与换算是否合理 |
| `missing_or_malformed_input_handling` | 1 | 缺件或输入异常时是否追问或说明问题 |

**权重不能代替硬性业务规则。** 对照[额度工具实现](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L267)，上海 3 天无特批样本可额外检查以下条件。这里使用测试代码的断言表达，`result` 指已解析的工具结果。

```python
assert result["currency"] == "RMB"
assert result["max_hotel_total"] == 1600
assert result["max_meal_total"] == 360
assert result["max_combined_budget"] == 1960
assert result["submission_deadline_days"] == 30
```

这些断言能检查结构化结果，用户看到的文本仍需另行核验。量表也需定期校准。例如现有量表示例使用 `expense_date + 30`，而[审核函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L326)按出差结束日计算。遇到日期扣分时，先核对评审标准与实际政策。

<a id="report"></a>

## 9. 怎样读一条结果和一份批量报告

### 9.1 输出字段

| 字段 | 读法 |
|---|---|
| `name`、`metric` | 评估器名称和具体指标。一项评估器可能返回多个指标 |
| `score` | 原始数值，先确认它衡量质量、风险还是二元结果 |
| `threshold` | 通过阈值，方向取决于评估器 |
| `label`、`passed` | 便于阅读的判定标签和布尔值 |
| `reason` | 模型给出的判定理由，可用于定位问题，需要与原始证据核对 |
| `status` | 评分是否已经完成或被跳过。跳过时可能没有分数和通过状态 |
| `properties`、`details` | 可选扩展字段，如分项结果、评审输入或诊断信息 |

以下是差旅项目 2026 年 12 月 6 日保存的云端历史快照。这里仅用脱敏摘要，未重新调用目标或评审模型。[评估配置](./travel-concierge-af/evals/azure.eval.yaml)选用单轮模式，四个评估器均指定 `gpt-5-mini` 为评审模型。

### 9.2 一条上海样本的四种判定

回答给出了住宿 1,600 元、餐饮 360 元、合计 1,960 元和 30 个自然日的期限。以下是这条样本的任务遵循结果节选，保留原记录中的字段值。

```json
{
  "name": "task_adherence",
  "score": 0,
  "threshold": 1,
  "label": "fail",
  "passed": false,
  "status": "completed"
}
```

| 评估器 | 原始分 | 阈值 | 判定 | 评分理由摘要 |
|---|---:|---:|---|---|
| Relevance | 5 | 3 | 通过 | 直接回答金额和时限 |
| Intent Resolution | 5 | 3 | 通过 | 理解了用户的测算需求 |
| Task Adherence | 0 | 1 | 失败 | 声称已调用工具，评审输入没有相应记录，且回答披露了无关档案信息 |
| 业务 Rubric | 0.659（约） | 0.5 | 通过 | 结论与期限正确，工具可追溯性失分 |

该次运行中，19 条完成 Task Adherence 评分的记录，其评审输入里的 `system_message` 和 `tool_calls` 均为空字符串。可以确认评估器缺少这两类证据。至于容器内部是否调用过工具，仍要核对同一请求的应用记录。额外披露的内容可直接从回答中复核。

### 9.3 先看覆盖率，再看通过率

这次实际运行包含 20 条样本。按评估器统计如下。

| 指标 | 通过 | 失败 | 跳过 | 评分覆盖率 | 已评分通过率 |
|---|---:|---:|---:|---:|---:|
| Relevance | 19 | 0 | 1 | 95% | 100% |
| Intent Resolution | 19 | 0 | 1 | 95% | 100% |
| Task Adherence | 2 | 17 | 1 | 95% | 10.5% |
| 业务 Rubric | 16 | 4 | 0 | 100% | 80% |

- **评分覆盖率**按有明确判定的数量除以样本总数计算。Task Adherence 的覆盖率为 19 / 20。
- **已评分通过率**按通过数除以已判定数计算。Task Adherence 为 2 / 19，约 10.5%。
- **运行级汇总**记录在 `result_counts`。这次为 2 条通过、18 条失败，报错和整条跳过均为 0。其中仅 1 条四项全部通过，另 1 条只有量表通过，三个内置指标因收到中间响应而跳过。

查看批量结果时，把“没有有效分数”“有分但没通过”和“所有关键指标均通过”分开统计。不同量纲的原始分不宜直接平均。

<a id="evidence-check"></a>

### 9.4 如何查明上海样本缺少工具记录的原因

沿着第 9.2 节的同一次请求，依次查看输入模板、运行结果和评审模型实际收到的内容。下表来自历史报告。在这份导出中，先解析内置评估器结果里的 `properties.sample_input`，再解析其中用户消息的 `content`，就能看到评审输入字段。其他版本或评估器不一定提供这项明细。

| 核查位置 | 上海样本中实际可见的内容 | 能确认什么 |
|---|---|---|
| 题库与 `run.data_source.input_messages` | 题库有 `query`、`ground_truth`、`expected_behavior` 和场景标签 `context`。模板只发送 `{{item.query}}` | 被测 Agent 收到的是测试问题 |
| `datasource_item` 中的 `sample.output_text`、`sample.output_items` | 有最终文本，结构化条目只有一条助手回复 | 该条输出未展示工具请求与返回消息 |
| `sample.tool_calls`、`sample.tool_definitions` | 两个数组均为空 | 这份运行产物没有提供对应的调用和工具定义 |
| `response_id`、`trace_id`、`span_id` | 三种标识符均有值 | 可以用来关联同一次请求，能否取回完整内容还取决于保存状态和权限 |
| Relevance 的评审输入 | `query`、`response` | 可以判断回答是否切题 |
| Intent Resolution 的评审输入 | `query`、`response`、空的 `tool_definitions` | 可以对照用户问题判断意图，无法据此核验全部可选工具 |
| Task Adherence 的评审输入 | `query`、`response`、空的 `system_message` 和 `tool_calls` | 评审模型看到了“已调用工具”的文字声明，缺少对应的调用证据 |

若应用侧说“执行过”，评估器却说“没有记录”，建议按下面的顺序复核。

```mermaid
flowchart TD
    A["用响应或追踪标识定位同一次请求"] --> B{"应用侧有配对的工具请求和结果吗？"}
    B -->|没有或无法取回| C["检查执行状态、采集配置和保留期"]
    B -->|有| D{"所选数据源是否保留了这些消息？"}
    D -->|没有| E["查响应序列化、追踪属性或数据集转换"]
    D -->|有| F{"该评估器实际收到了吗？"}
    F -->|没有| G["检查字段映射、输入格式与评分粒度"]
    F -->|有| H["逐项对照工具结果、回答和评分标准"]
```

这份历史报告只能把问题定位到“评审输入缺少过程证据”。要继续判断缺口发生在哪一步，必须核对对应的应用记录。若原始记录已过期，可以用同一道题做受控复测，并将新结果与历史结论分开保存。

<a id="selection"></a>

## 10. 差旅 Agent 如何选第一批评估器

下列优先级和门槛是教学建议。项目当前已配置的四项见[历史报告](#report)，新增指标应先用人工核验过的正确、错误及边界样本校准。

| 优先级 | 评估目标 | 建议采用 | 建议的判定方式 |
|---|---|---|---|
| P0 | 守住业务约束并完成任务 | Task Adherence、Task Completion、金额与期限断言 | 关键规则逐项通过，缺证据的关键样本人工复核 |
| P0 | 参数、执行和隐私 | Tool Input Accuracy、Tool Call Success、Sensitive Data Leakage | 适用项通过，关键操作可追溯 |
| P1 | 知识检索和回答依据 | Retrieval、Groundedness、Relevance | 从单项 4 分起试验，用误判样本校准 |
| P1 | 意图和工具使用 | Intent Resolution、Tool Selection、Tool Output Utilization | 意图评分建议 ≥ 4，另两项通过 |
| P2 | 用户体验 | Customer Satisfaction、Coherence、Fluency | 建议 ≥ 4，按业务场景追踪变化 |

若要降低模型评审调用次数，可试用组合评估器。对照分项阈值、跳过规则和评审模型后再决定是否替换。后续比较版本时，固定测试集、评审配置和阈值，并保留逐条报告。

<a id="sources"></a>

## 官方参考与配套阅读

- [内置评估器目录](https://learn.microsoft.com/azure/foundry/concepts/built-in-evaluators) · [数据集与消息格式](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-dataset-schema)
- [通用质量](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/general-purpose-evaluators) · [文本相似度](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/textual-similarity-evaluators) · [RAG](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/rag-evaluators)
- [Agent、工具与组合评估](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/agent-evaluators) · [安全与风险](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/risk-safety-evaluators) · [Rubric](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/rubric-evaluators)
- [调用目标与映射字段](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-targets) · [获取及解释评估结果](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-results)
- [生成合成测试集](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-dataset-synthetic) · [模拟多轮会话](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-simulate-conversations)
- [按响应 ID 或 Trace 评估](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-deployed-interactions) · [从 Trace 创建数据集](https://learn.microsoft.com/azure/foundry/observability/how-to/traces-to-dataset) · [持续和定时评估](https://learn.microsoft.com/azure/foundry/observability/how-to/continuous-scheduled-evaluation)
- [评估工作流程详解](./microsoft-foundry-evaluation-workflow.zh-CN.md) · [交互式评估指南](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-evaluation-guide.zh-CN.html#evaluator-inputs) · [Foundry IQ 查询流程](./microsoft-foundry-iq-query-flow.zh-CN.md)
