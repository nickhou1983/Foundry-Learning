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

**直接查阅**　[字段与映射](#fields) · [结果字段和真实报告](#report) · [项目选型建议](#selection) · [官方文档](#sources)

<a id="fields"></a>

## 1. 输入字段与映射

### 一条样本可以包含什么

| 字段 | 存放什么 | 应从哪里取得 |
|---|---|---|
| `query` | 用户问题，复杂场景可含系统指令和历史消息 | 测试题或真实请求 |
| `response` | 待评估的回答文本或结构化响应 | 目标本次生成的结果，或已保存的历史回答 |
| `ground_truth` | 经核验的参考结论和必要要点 | 业务系统、专家标注或测试数据 |
| `context` | 可用于核对回答的政策片段、检索内容等证据 | 实际检索结果或明确指定的参考资料 |
| `messages` | 按顺序排列的消息，包含角色、内容、可见的工具交互 | 会话记录 |
| `tool_definitions` | 可用工具列表、用途、参数类型与必填项 | 被测版本使用的工具定义 |
| `tool_calls` | 工具名、参数和调用标识等 | 实际执行记录。返回值和异常应能与调用对应 |
| `actions` | 已发生的步骤，支持文本或消息对象列表 | 实际操作记录 |
| `expected_actions` | 预期工具名、顺序和可选参数 | 业务流程设计 |
| `retrieved_documents` | 排序后的文档 ID 和检索分数 | 检索系统 |
| `retrieval_ground_truth` | 该问题下每篇文档的人工相关性标签 | 人工标注集 |
| `expected_behavior` | 项目自定义的预期行为描述 | 测试设计者编写，供显式使用它的自定义评估器读取 |

**参考答案、检索证据与工具记录各有用途。** 参考答案说明“应该答什么”，检索证据说明“回答有哪些依据”，工具记录说明“实际上做了什么”。例如，差旅[种子集首行](./travel-concierge-af/.foundry/datasets/travel-concierge-af-eval-seed-v1.jsonl#L1)的 `context` 值是 `happy_path_domestic`，适合按场景分组。若要评有据性，应另行映射政策正文。

### 数据集字段与本次输出如何区分

| 评估器要读的内容 | 云端 `data_mapping` 常用表达式 | 使用条件 |
|---|---|---|
| 测试问题 | `{{item.query}}` | 数据源有 `query` 列 |
| 历史回答 | `{{item.response}}` | 直接评价已有问答 |
| 本次生成的纯文本 | `{{sample.output_text}}` | 调用目标后评价文本质量 |
| 本次生成的结构化交互 | `{{sample.output_items}}` | 目标输出确实包含需要的调用、结果等条目 |
| 参考答案或上下文 | `{{item.ground_truth}}`、`{{item.context}}` | 已核对字段内容符合评估目的 |
| 已保存的整段会话 | `{{item.messages}}` | 使用消息格式，评估器支持所选粒度 |

`item` 取数据源中的字段，`sample` 取本次生成的输出。给被测 Agent 的输入模板通常只发送问题，参考答案留给评估器。下例是直接调用 Agent 时 Task Adherence 的映射片段。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_items}}"
}
```

以下各表重点列出**样本输入**。模型评审还须配置兼容的评审模型部署。阈值、语言、匹配模式等属于评估器配置，通常不随每一条样本重复提交。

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
- [评估工作流程详解](./microsoft-foundry-evaluation-workflow.zh-CN.md) · [交互式评估指南](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-evaluation-guide.zh-CN.html#evaluator-inputs) · [Foundry IQ 查询流程](./microsoft-foundry-iq-query-flow.zh-CN.md)
