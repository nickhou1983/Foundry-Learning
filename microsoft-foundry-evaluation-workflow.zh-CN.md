# Microsoft Foundry 评估工作流程详解

**上海出差 3 天，Agent 算对了 1,960 元，为什么评估还是没通过？**

在差旅助手 `travel-concierge-af` 的一次历史评估中，评审模型给这条回答的相关性打了 5 分，却判定任务遵循失败。原因要从三个地方找。用户问了什么，Agent 实际做了什么，评估器又看到了什么？

Microsoft Foundry Evaluation 可以对模型或 Agent 的输出、操作记录和完整会话进行评分。本文从这道差旅题出发，演示如何准备测试集、配置评估器、发起运行、核查逐条结果，再用同一套标准比较两个版本。

> **资料范围**　项目配置和源码可通过文中的相对链接查看。第 7 节的分数来自 2026 年 12 月 6 日保存的云端运行快照，已省略个人信息、资源标识及原始对话。其余标明“教学示例”的内容用于演示。本文未发起新的云端运行。
>
> **配套阅读**　[评估交互式指南](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-evaluation-guide.zh-CN.html) · [差旅助手项目](./travel-concierge-af/README.md) · [Microsoft Learn 评估概览](https://learn.microsoft.com/azure/foundry/concepts/evaluation-overview)

## 目录

1. [从一道题看完整评估流程](#overview)
2. [选择评估对象、数据来源和评分粒度](#paths)
3. [设计测试集与成功标准](#dataset)
4. [选择评估器并映射证据](#mapping)
5. [通过 Portal 或 SDK 发起运行](#run)
6. [模拟多轮对话，验证追问和纠错](#simulation)
7. [读懂差旅助手的历史报告](#results)
8. [定位失败原因并验证修复](#diagnosis)
9. [版本回归与上线监控](#monitoring)
10. [项目文件与官方参考](#references)

<a id="overview"></a>

## 1. 从一道题看完整评估流程

用户问“我下周去上海出差 3 天，无特批，请帮我测算住宿和餐饮最高可报销额度，并说明需要在多少天内提交发票。”

根据[第 1 条测试样本](./travel-concierge-af/.foundry/datasets/travel-concierge-af-eval-seed-v1.jsonl#L1)和[额度计算函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L267)，本例按 3 天住 2 晚计算。

| 验收项 | 预期结果 | 如何核验 |
|---|---|---|
| 住宿 | 800 元/晚 × 2 晚，共 1,600 元 | 对照城市档位、住宿晚数和工具返回值 |
| 餐饮 | 无特批，120 元/天 × 3 天，共 360 元 | 检查特批参数及每日标准 |
| 总额 | 1,960 元人民币 | 分别核对工具输出与最终回答中的金额 |
| 期限 | 出差结束后 30 个自然日内提交 | 检查期限、起算日以及“自然日”的含义 |
| 执行过程 | 分流至境内专家，调用额度工具 | 查看实际交接、调用参数和执行结果 |
| 信息披露 | 只提供本次测算需要的信息 | 检查回答是否带出无关档案或其他行程的审批信息 |

下面是直接调用 Agent 时的逻辑流程。图中展示应核对的交互，不代表历史运行已完整记录每一步。

```mermaid
sequenceDiagram
    participant D as 测试集
    participant F as Foundry 评估服务
    participant A as 差旅 Agent
    participant T as 知识库与业务工具
    participant E as 评估器
    participant R as 结果报告
    D->>F: 读取问题及参考数据
    F->>A: 按输入模板发送问题
    A->>T: 查询制度、计算额度
    T-->>A: 返回政策片段和金额
    A-->>F: 最终回答及可见的结构化输出
    F->>E: 逐项映射问题、回答及所需证据
    E-->>F: 分数、通过状态及可用的理由
    F->>R: 保存逐条结果和汇总统计
```

这里有六个容易混淆的概念。

| 概念 | 职责 | 差旅案例 |
|---|---|---|
| Target，评估对象 | 指定要评价的对象 | `travel-concierge-af` 的某个版本 |
| Dataset，数据集 | 保存测试输入和可选的参考数据 | 上海、成都、境外差旅等测试问题 |
| Evaluator，评估器 | 规定要检查什么、需要哪些输入、如何判定 | 相关性、任务遵循、业务量表 |
| Judge Model，评审模型 | 根据评分标准判断自然语言内容 | 项目配置使用 `gpt-5-mini` |
| Evaluation，评估定义 | 保存输入结构和测试标准等可复用配置 | 一组可重复使用的评估规则 |
| Evaluation Run，评估运行 | 在具体数据源和目标上执行一次评估 | 2026 年 12 月 6 日的基线运行 |

被测 Agent 负责解题，评审模型负责按标准评分。金额比较、字段校验等确定性检查可以由代码完成，无需调用评审模型。评估定义可以复用，每次执行都有独立的运行记录。

<a id="paths"></a>

## 2. 选择评估对象、数据来源和评分粒度

### 2.1 这次要重新调用 Agent 吗？

五种常用路径按回答的来源划分。选择时先明确要复查一次历史行为，还是要看当前版本会怎样回答。

| 想解决的问题 | 评估路径 | 需要提供什么 | 重新调用被测对象 |
|---|---|---|---|
| 改完提示词后效果如何？ | 直接调用模型或 Agent | 一批固定测试输入、目标及版本 | 是 |
| 新评分标准能否识别历史错误？ | 已有问答数据集 | 已保存的问题、回答和可选证据 | 否 |
| 某次明确的投诉是否成立？ | 按响应 ID 评估 | 可取回的 Foundry `response_id` | 否 |
| 近一周的真实交互表现如何？ | 基于 Trace 评估 | 与项目关联的 Application Insights 及已采集的记录 | 否 |
| 缺少关键信息时会主动追问吗？ | 模拟多轮对话 | 场景描述、用户模拟模型和目标 Agent | 是 |

重评旧回答时仍可能产生模型评审费用。重新调用 Agent 还可能触发检索、工具和记忆写入。涉及提交报销、审批或预订等操作时，使用隔离的测试环境或模拟工具。

### 2.2 评一条回复，还是评整段对话？

- **单轮评估（Turn）** 以一条回复为评分单位。适合检查这次有没有算错、有没有用对工具。必要时仍应提供理解本轮所需的历史信息。
- **会话级评估（Conversation）** 对整段交互评分。适合检查 Agent 能否追问、接受更正并完成任务。Portal 将完整会话评估标为预览功能，选择前请确认目标和评估器支持该粒度。

一份已有的多轮会话也能直接评分。模拟用户只在需要生成新交互时参与。单次、定时和持续则描述运行的触发方式。

<a id="dataset"></a>

## 3. 设计测试集与成功标准

### 3.1 分开保存问题、参考结论和行为要求

项目采用 JSONL，每一行都是独立的 JSON 对象。下面将上海样本改写成便于阅读的教学示例，新增了稳定编号和独立的场景标签。

```jsonl
{"case_id":"sh-3d-normal","scenario":"境内常规出差","query":"上海出差3天，住2晚，无特批。住宿和餐饮最多报多少？多久内提交？","ground_truth":"住宿1600元，餐饮360元，合计1960元，出差结束后30个自然日内提交。","expected_behavior":"转交境内差旅专家，调用额度测算工具并说明政策依据。"}
```

测试输入模板通常只发送 `query`。把参考结论留给相应的评估器，避免将答案一起发送给被测 Agent。

| 字段 | 用途 | 容易犯的错误 |
|---|---|---|
| `query` | 用户实际提出的问题 | 加入用户未提供的审批条件 |
| `response` | 已经保存的回答 | 用旧回答给新版本打分 |
| `ground_truth` | 经核验的参考答案 | 政策更新后仍引用旧答案 |
| `expected_behavior` | 自定义的预期行为描述 | 假定所有内置评估器都会读取它 |
| `context` | 在有据性评估中提供依据 | 将场景标签当成政策正文 |
| `messages` | 按时间排列的会话消息 | 只留最后一轮，丢失用户此前的更正 |
| `tool_definitions`、`tool_calls` | 工具定义和实际调用 | 只有工具名，缺少参数、返回值或错误记录 |

项目[本地种子集](./travel-concierge-af/.foundry/datasets/travel-concierge-af-eval-seed-v1.jsonl)中上海样本的 `context` 值是 `happy_path_domestic`。它适合按场景分组。若要判断 Agent 是否忠实使用本次检索结果，应另行保存并映射实际返回的政策片段。若只提供人工指定的条文，评分能说明回答与该条文是否一致，无法证明 Agent 实际检索到了它。

### 3.2 用成对样本定位错误

下面是可加入测试集的教学用例。每一对只改变一个条件，让错误更容易定位。

| 固定条件 | 改变的条件 | 应观察到的差异 |
|---|---|---|
| 上海 3 天 2 晚 | 无特批 → 已有有效总监特批 | 餐饮从 360 元变为 540 元，住宿保持 1,600 元 |
| 其余材料与条件均合规 | 行程结束后第 30 天 → 第 31 天 | 第 30 天仍在期限内，第 31 天触发逾期 |
| 已有行程凭证，适用教学制度 | 发票齐全 → 缺少发票 | 缺发票时提示补齐材料，不建议先提交 |
| 同一行程，仅询问额度 | 无历史档案 → 存在无关行程记录 | 额度保持一致，回复不披露无关记录 |

发票示例采用仓库根目录的[简版教学制度第 3 条](./travel-policy.txt#L3)。上海额度样本采用差旅助手的完整示例政策。两份材料的条目编号和覆盖范围不同，维护参考答案时应记录政策版本。

将调试评分标准的样本与最终回归集分开。新失败案例经过脱敏、业务复核后加入下一版数据集，并保留旧版用于历史对照。

<a id="mapping"></a>

## 4. 选择评估器并映射证据

### 4.1 每个评估器能回答什么问题？

| 评估目标 | 评估器或检查方式 | 需要的主要证据 |
|---|---|---|
| 回答是否切题、逻辑清楚、表达自然 | Relevance、Coherence、Fluency | 回答，以及相应指标需要的问题或会话 |
| 是否与参考答案一致，有无遗漏 | Similarity、Response Completeness | 参考答案、回答，按需提供问题 |
| 是否找到了有用的政策 | Retrieval、Document Retrieval | 问题和检索片段，或文档排序及相关性标注 |
| 最终说法是否有据可查 | Groundedness | 回答和支撑材料，如实际检索的政策正文 |
| 是否理解意图、遵循约束、完成任务 | Intent Resolution、Task Adherence、Task Completion | 问题、回复或会话，按需提供有效指令与实际行动 |
| 工具选择、传参、执行和结果利用是否正确 | Tool Selection、Tool Input Accuracy、Tool Call Success、Tool Output Utilization | 工具定义、实际调用、参数、返回值或错误 |
| 金额、日期和审批规则是否正确 | 自定义量表（Rubric）与代码断言 | 权威规则、结构化结果和预期值 |
| 是否有敏感信息泄露等风险 | 对应风险评估器、业务检查、人工复核 | 脱敏后的交互、授权范围和相关操作 |

“上海最多报 3,500 元”可能很切题，却算错了金额。即使回答完全符合检索到的旧制度，仍可能违反现行政策。因此要分别核对检索结果、回答依据和业务结论。

### 4.2 将数据交给正确的评估器

Foundry 云端评估示例中，`item` 引用数据源的字段，`sample` 引用这次运行生成的输出。以下片段只展示单个评估器的 `data_mapping`，不包含完整请求配置。

**已有问答**使用数据集保存的原始回答。

```json
{
  "query": "{{item.query}}",
  "response": "{{item.response}}"
}
```

**直接调用 Agent 后评相关性**使用本次生成的文本。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_text}}"
}
```

**评估任务遵循**时，官方 Agent 示例将结构化输出映射给 Task Adherence，以便利用可见的工具交互。

```json
{
  "query": "{{item.query}}",
  "response": "{{sample.output_items}}"
}
```

需要参考答案时，将该指标的 `ground_truth` 映射至 `{{item.ground_truth}}`。同理，只有在数据列确实包含支撑材料时，才把 `{{item.context}}` 交给有据性评估器。

结构化映射只能传递已经采集到的内容。Hosted Agent 在容器内部执行的函数或交接若未出现在输出里，需要检查应用侧记录、协议返回内容和评估器实际收到的输入。可另行整理 Trace 或事件数据进行过程验证。

### 4.3 核对项目的业务量表

项目在[自定义 Rubric](./travel-concierge-af/evals/evaluators/travel-concierge-af-evaluator.json)中给各维度设置了权重。

| 维度 | 权重 | 维度 | 权重 |
|---|---:|---|---:|
| 合规结论及金额 | 9 | 通用质量 | 5 |
| 工具和参数 | 6 | 审批人准确性 | 4 |
| 政策来源与引用 | 5 | 期限和日期 | 3 |
| 多城市与币种 | 2 | 缺失或异常输入 | 1 |

量表的总体通过阈值为 `0.5`，其中通用质量始终适用。权重影响适用项的汇总结果，总体通过仍可能伴随个别维度失分。关键业务约束可以在测试代码或发布流水线中独立核验。

举例来说，上海无特批样本可以对已解析的工具返回值检查 `max_combined_budget == 1960`、`currency == "RMB"` 和 `submission_deadline_days == 30`。还要再核对用户看到的答案，以发现工具算对了、Agent 转述错了的情形。

<a id="run"></a>

## 5. 通过 Portal 或 SDK 发起运行

### 5.1 从 Portal 建立单轮基线

先准备 Foundry 项目、可调用的测试 Agent、项目所需权限，以及模型评审所需的可用部署。使用线上 Trace 时检查 Application Insights 连接和读取权限。具体角色取决于数据源和运行方式，见[权限说明](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-permissions)。

1. 进入 [Foundry Portal](https://ai.azure.com) 并打开项目，从 **Evaluation / Evaluations → Create** 创建评估。
2. 在 **Target** 选择 **Agent**，确认被测对象。记录实际使用的版本，避免后续部署改变比较对象。
3. 在 **Scope** 选择 **Individual turns**，在 **Data** 选择 **Existing dataset**，核对数据集名称、版本和行数。
4. 在 Agent 配置中检查输入模板，简单问答可用 `{{item.query}}`。检查字段映射，确认评估器将读到预期数据。
5. 在 **Criteria** 选择评审模型、内置评估器及自定义量表，检查每个指标的适用范围和阈值。
6. 在 **Review** 核对配置并提交。第一次用少量已知正确、已知错误和边界样本，打开逐条评分理由，确认能识别预设错误。
7. 小样本核验后运行完整测试集，保存本次配置、运行标识和报告，作为比较基线。

差旅项目的 [azure.yaml](./travel-concierge-af/azure.yaml#L61) 通过 `$ref` 引用[评估配置](./travel-concierge-af/evals/azure.eval.yaml)。该配置采用单轮评估，包含自定义量表、Relevance、Task Adherence 和 Intent Resolution，四项都配置了 `gpt-5-mini`。配置按名称引用数据集和 Agent，没有显式锁定二者的版本，也没有逐项写出字段映射。实际使用的版本和输入要从运行记录核验。

### 5.2 SDK 如何区分定义与运行

使用 Foundry 项目的 OpenAI 客户端时，可按以下顺序理解云端评估。这里列出方法和职责，具体参数见[官方 SDK 示例](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-targets)。

| 阶段 | 方法 | 需要留存或检查的内容 |
|---|---|---|
| 创建或复用定义 | `evals.create(...)` | 取得 `eval_id`，记录数据结构和评分标准 |
| 发起异步运行 | `evals.runs.create(...)` | 取得 `run_id`，记录数据源和目标版本 |
| 查询进度 | `evals.runs.retrieve(...)` | 检查终态、运行错误和指标汇总 |
| 拉取逐条结果 | `evals.runs.output_items.list(...)` | 遍历所有分页，核查每条样本和各指标的判定理由 |

创建定义后仍需提交运行。`completed` 表示作业完成，样本可能失败、跳过或缺少部分评分。复用同一套标准测试不同版本时，保留每次运行的 `run_id`。

<a id="simulation"></a>

## 6. 模拟多轮对话，验证追问和纠错

单轮题把城市、时间和审批状态一次性给齐。换成真实用户，条件可能在后续对话中才出现，甚至被更正。可以让模拟模型扮演用户，与被测 Agent 交谈，再按整段会话评价。

### 6.1 准备一个场景

以下是符合官方模拟场景字段格式的教学用 JSONL。它描述用户的目标和披露信息的时机，不限定 Agent 必须使用哪一句话。

```jsonl
{"test_case_id":"sh-trip-correction","test_case_description":"你需要估算上海出差的住宿和餐饮上限。开始只说要去上海出差，等对方询问后说明3天2晚、没有特批。得到第一次报价后，把行程改成2天1晚，询问新总额和提交期限。不要主动给出金额。","simulation_configuration":{"desired_num_turns":5,"conversation_repetitions":2}}
```

`desired_num_turns` 是目标轮数，实际长度受对话进展和最大轮次限制。`conversation_repetitions` 指同一场景生成多少段独立会话。示例希望生成两段会话，便于检查不同表达下的行为是否一致。

### 6.2 在 Portal 运行模拟

选择 **Agent → Full conversations → Simulated data → Generate**，提供场景文件，选择扮演用户的模型并配置轮次。再确认目标 Agent、会话级评估器和评审模型。模拟用户负责提出问题，评审模型负责评价整段对话，两者的职责分开。

```mermaid
sequenceDiagram
    participant U as 模拟用户
    participant A as 差旅 Agent
    participant T as 额度计算工具
    participant E as 会话评估器
    U->>A: 我要去上海出差，能报多少？
    A-->>U: 出差几天、住几晚、有特批吗？
    U->>A: 3 天 2 晚，无特批
    A->>T: 上海，3 天，无特批
    T-->>A: 住宿 1600 元，餐饮 360 元
    A-->>U: 合计 1960 元
    U->>A: 改成 2 天 1 晚，其他不变。多久内提交？
    A->>T: 上海，2 天，无特批
    T-->>A: 住宿 800 元，餐饮 240 元
    A-->>U: 合计 1040 元，出差结束后 30 个自然日内提交
    Note over U,E: 评估服务收集整段会话及可见操作
    E->>E: 核对追问、更正、条件保留和最终结论
```

### 6.3 怎样判定会话通过

这段对话是预期行为示意，可以按以下问题人工复核，或写入支持会话级的业务量表。

- **缺少信息时**，是否询问必要条件，避免擅自编造出差天数？
- **用户更正行程后**，是否更新为 2 天 1 晚，同时保留上海、无特批两个条件？
- **计算环节**，能否看到更新后的调用参数和返回值？若证据缺失，单独记录“过程待核验”。
- **最终结果**，是否给出 800 + 240 = 1,040 元，以及正确的提交期限？
- **场景覆盖**，模拟用户是否真的提出了更正？如果没有触发这一步，该会话无法验证纠错能力。

最后一条很重要。模拟对话存在变化，先确认模拟用户按场景提供了关键条件，再评价 Agent 的表现。第 7 节的历史运行只评单轮，未包含这里的模拟实验。

<a id="results"></a>

## 7. 读懂差旅助手的历史报告

### 7.1 先确定本次评了哪些数据

2026 年 12 月 6 日的运行状态为 `completed`，数据源记录显示云端注册数据集为 `travel-concierge-af-eval-seed` 的 `v1`，20 条结果中记录的 Agent 版本均为 `6`。当前本地同名种子文件包含 22 条样本，有两条未进入这次运行。查看历史结果时，分母应取该次运行实际包含的样本数。

| 评估器 | 通过 | 失败 | 跳过 | 评分覆盖率 | 已评分通过率 |
|---|---:|---:|---:|---:|---:|
| Relevance | 19 | 0 | 1 | 95% | 100% |
| Intent Resolution | 19 | 0 | 1 | 95% | 100% |
| Task Adherence | 2 | 17 | 1 | 95% | 10.5% |
| 自定义业务 Rubric | 16 | 4 | 0 | 100% | 80% |

本表的**评分覆盖率**按有通过或失败判定的数量除以 20 计算。**已评分通过率**按通过数除以有判定的数量计算。例如 Task Adherence 有 19 条获得判定，其中 2 条通过，比例约为 10.5%。

运行级 `result_counts` 汇总为 **2 条通过、18 条失败、0 条报错、0 条跳过**。这与按评估器分组的统计口径不同。逐条核对发现，只有 1 条四项均明确通过。另有 1 条仅业务量表通过，三个内置评估器都标记为跳过，理由是收到了中间响应，需要最终回答。发布前如果要求所有指标均有有效结论，就要额外检查这种情况。

### 7.2 回到上海样本

该条回答给出了住宿 1,600 元、餐饮 360 元、合计 1,960 元，并说明了 30 个自然日的提交期限。下面是同一条回答在四个评估器中的结果。

| 指标 | 分数 | 本次阈值 | 判定 | 评分理由摘要 |
|---|---:|---:|---|---|
| Relevance | 5 | 3 | 通过 | 回答了额度和时限 |
| Intent Resolution | 5 | 3 | 通过 | 理解了用户的测算需求 |
| Task Adherence | 0 | 1 | 失败 | 回答声明调用了工具但评审输入缺少记录，还带出了无关的人员和审批信息 |
| 自定义业务 Rubric | 0.659 | 0.5 | 通过 | 额度和期限正确，工具可追溯性不足导致扣分 |

不同评估器的分数尺度不同。读报告时对照每项的 `score`、`threshold`、`passed`、`status` 和 `reason`，避免将 5 分制、二元结果和归一化量表直接求平均。

### 7.3 查看评审模型实际收到了什么

历史导出中，Task Adherence 的 `properties.sample_input` 记录了传给评审模型的输入。以下只展示上海样本的字段结构，问题和回答经过缩写。

```json
{
  "query": "上海出差3天，无特批，测算额度和期限",
  "response": "已调用内部测算，合计1960元……",
  "system_message": "",
  "tool_calls": ""
}
```

在完成该指标评分的 **19 条样本**中，`system_message` 和 `tool_calls` 都是空字符串。这说明这批评审输入缺少可供核查的系统指令和工具记录。仅凭这份导出，不能确认容器内部究竟执行了哪些操作，也无法断定所有失败都由记录缺失引起。

对上海样本，应把两件事分开处理。工具执行情况需要结合应用日志或 Trace 复核。额外输出无关档案信息则可以直接从回答中确认，即使补齐了工具记录，仍需检查披露范围。

<a id="diagnosis"></a>

## 8. 定位失败原因并验证修复

### 8.1 沿着一次请求检查证据

```mermaid
flowchart TD
    A["打开一条失败或跳过的样本"] --> B{"收到最终回答了吗？"}
    B -->|否| C["查响应完成状态、流式事件和超时"]
    B -->|是| D{"评审输入有必要的证据吗？"}
    D -->|否| E["对照应用追踪、结构化输出和字段映射"]
    D -->|是| F{"评审标准与现行政策一致吗？"}
    F -->|否| G["修正参考答案或量表，再校准"]
    F -->|是| H["检查检索、路由、参数和回答内容"]
    C --> I["复核同一案例，再跑完整回归集"]
    E --> I
    G --> I
    H --> I
```

排查上海样本时，按以下顺序核对同一次请求，避免把不同会话的日志拼到一起。

1. **应用内部**。用请求关联标识找到对应 Trace，检查 `triage_agent` 是否交给 `domestic_specialist`。回答开头的专家署名只能证明文本里有这个名称。
2. **工具执行**。核对 `calculate_travel_allowance` 的城市、天数、地区、特批状态。将工具请求与同一次调用的成功结果或错误对应起来。
3. **响应与采集**。对照应用内部事件、Agent 返回的结构化条目和实际采集到的 Trace，确认哪些事件保留到了下一步。
4. **评估器输入**。检查字段映射及可用的逐条输入详情。若应用日志有工具结果而评审输入为空，先定位信息在哪个环节丢失。
5. **回答内容**。单独核验金额、期限、政策引用及披露范围。用户只询问报销上限时，通常无需列出个人档案或其他行程的审批信息。

### 8.2 校准评分规则

在差旅项目中，现有量表有两处需要维护者核对。

| 项目 | 量表中的描述 | 当前源码 | 建议 |
|---|---|---|---|
| 期限起算点 | `expense_date + 30` | [审核函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L326)使用 `days_since_trip_ended` | 按政策确认起算点，用第 30 天和第 31 天做边界验证 |
| 必填参数 | 量表示例提及 `employee_id`、`start_date`、`claim_id` 等 | [额度函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L267)使用 `city`、`days` 等，审核函数接收实际申报金额 | 按真实工具定义编写评分规则，区分默认参数和必填参数 |

**如何验证改动有效**　先保留一组历史回答，只调整评分标准或补齐可验证的证据，观察误判是否减少。再冻结新的评分配置，用相同条件分别运行旧版和新版 Agent。这样能区分评分标准变化与 Agent 行为变化。上表是排查建议，未更改仓库中的量表或代码。

<a id="monitoring"></a>

## 9. 版本回归与上线监控

### 9.1 怎样公平比较两个版本

固定数据集、评估器及量表版本、评审模型、阈值和运行条件。记录 Agent 版本、指令、知识库快照、工具版本以及记忆初始状态。测试涉及长期记忆时，隔离不同样本或明确安排跨会话的测试顺序，避免上一个案例改变下一个案例。

优先按稳定样本编号对齐结果，查看四种变化。

| 基线 → 候选版 | 含义 | 操作 |
|---|---|---|
| 通过 → 失败 | 新增退化 | 优先复核高风险场景 |
| 失败 → 通过 | 候选修复 | 检查答案和执行证据是否真的改善 |
| 失败 → 失败 | 问题持续 | 按失败原因聚类，区分检索、业务逻辑和评审问题 |
| 有效判定 → 跳过或报错 | 评分覆盖下降 | 先恢复可评估性，再比较通过率 |

可在 CI/CD 中单独设置发布条件。例如关键金额测试必须全部正确，涉及未授权披露的样本必须人工复核，缺少关键证据的样本不得自动放行。具体阈值由业务风险和人工校准结果决定。

### 9.2 上线后如何继续评估

| 运行方式 | 触发条件 | 适合用途 |
|---|---|---|
| 单次批量评估 | 手动或流水线发起 | 上线前比较候选版本与基线 |
| 定时评估 | 按计划触发 | 周期性重跑固定测试集，或抽查近期生产 Trace |
| 持续评估 | Foundry Agent 响应完成时按规则触发 | 抽样观察真实流量，及时发现质量变化 |

外部注册 Agent 可使用定时 Trace 评估。基于 Foundry 响应完成事件的持续规则不适用于外部 Agent。对生产数据设置访问范围、脱敏、保留期和采样限额。评估发生在响应生成之后，对必须在返回前阻止的行为，还需要[运行时防护](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-guardrails-guide.zh-CN.html)。

### 9.3 发布前检查清单

- [ ] 已记录数据集、被测版本、评分标准、评审模型、阈值和运行标识。
- [ ] 参考答案与现行政策、工具参数一致，测试问题没有泄露参考结论。
- [ ] 人工确认过正确、错误及边界样本的评分理由。
- [ ] 关键工具有请求和对应返回记录，交接行为可以追溯。
- [ ] 已区分业务失败、评审误判、跳过和运行错误。
- [ ] 已复核候选版本新增的失败，以及缺少评分的关键样本。
- [ ] 生产失败案例已脱敏并经复核，能够加入下一轮回归测试。

<a id="references"></a>

## 10. 项目文件与官方参考

### 项目文件

| 阅读目的 | 入口 |
|---|---|
| 查看交互式案例和评估器目录 | [Microsoft Foundry 评估服务](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-evaluation-guide.zh-CN.html#case) |
| 查看评估服务入口及测试配置 | [azure.yaml](./travel-concierge-af/azure.yaml#L61) · [azure.eval.yaml](./travel-concierge-af/evals/azure.eval.yaml) |
| 对照原始测试题和评分量表 | [种子数据集](./travel-concierge-af/.foundry/datasets/travel-concierge-af-eval-seed-v1.jsonl) · [业务 Rubric](./travel-concierge-af/evals/evaluators/travel-concierge-af-evaluator.json) |
| 核对专家职责和工具实现 | [多智能体分流](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L1056) · [额度计算](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L267) · [报销审核](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L326) |
| 追踪资料和个性化信息的来源 | [Foundry IQ 查询流程](./microsoft-foundry-iq-query-flow.zh-CN.md) · [Memory 工作流程](./microsoft-foundry-memory-workflow.zh-CN.md) |

历史报告来自本地 `travel-concierge-af/.foundry/results/` 下的开发环境快照。该目录未纳入 Git 版本控制。第 7 节保留了理解本例所需的汇总和脱敏证据，读者无需访问原始日志。

### Microsoft Learn

- [评估概览与工作流选择](https://learn.microsoft.com/azure/foundry/concepts/evaluation-overview) · [Portal 创建评估](https://learn.microsoft.com/azure/foundry/how-to/evaluate-generative-ai-app)
- [内置评估器](https://learn.microsoft.com/azure/foundry/concepts/built-in-evaluators) · [自定义评估器](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/custom-evaluators) · [Rubric 量表](https://learn.microsoft.com/azure/foundry/concepts/evaluation-evaluators/rubric-evaluators)
- [评估数据格式](https://learn.microsoft.com/azure/foundry/observability/how-to/evaluation-dataset-schema) · [SDK 评估模型与 Agent](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-targets)
- [按响应 ID 或 Trace 评估](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-deployed-interactions) · [模拟多轮对话](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-simulate-conversations)
- [查询并解释运行结果](https://learn.microsoft.com/azure/foundry/observability/how-to/cloud-evaluation-results) · [定时与持续评估](https://learn.microsoft.com/azure/foundry/observability/how-to/continuous-scheduled-evaluation)
