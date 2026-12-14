# Microsoft Foundry Memory 工作流程详解

**为什么 Agent 刚说“记住了”，换个会话却答不上来？**

同一个会话里，Agent 可以从上文读到你刚说过的话。换个会话后，它需要从长期记忆库里找到相关信息，再把信息放进这次模型调用的上下文。这两次回答可能完全一样，背后的数据来源却不同。

本文沿着一个差旅案例，分别追踪**一条偏好如何写入**和**一个新问题如何读到它**。核心机制是提取（Extraction）、整合（Consolidation）和检索（Retrieval）。它们改变的是记忆库里的记录和模型本次看到的上下文，模型权重保持不变。

> **阅读范围**　依据 Microsoft Learn 的 Foundry Agent Service Memory 预览版文档及项目中的 Python 示例。对话、时间线和记忆内容均为教学示例，未调用线上服务。图中按逻辑阶段展示，服务内部提示词、检索排序公式和物理存储实现未公开。也可打开[交互式指南](https://nickhou1983.github.io/Foundry-Learning/microsoft-foundry-memory-guide.zh-CN.html#workflows)查看分步演示。

## 1. 用两次会话看完整流程

**周一，会话 A**。小林说“我出差一般选靠窗的座位。下周去深圳三天，周三上午在南山开会。先帮我比较两趟航班，还不用订。”

Agent 在本轮就能考虑靠窗偏好，因为这句话在当前输入里。若使用挂载 Memory Search Tool 的 Prompt Agent，服务会在回复后安排一次记忆更新。等更新完成，库里可能有“出差通常偏好靠窗”和“比较过去深圳的航班，尚未订票”两类信息。

**周二，会话 B**。小林在另一个设备上开启新对话，问“昨天深圳那趟，选能赶上开会的早班机吧，座位照旧。”

| 这句话里的线索 | Agent 需要什么 | 从哪里获取 |
|---|---|---|
| “昨天深圳那趟” | 目的地、行程线索、上次讨论到哪一步 | 与本轮相关的历史摘要 |
| “赶上开会” | 会议地点、准确开始时间和交通时间 | 摘要给出线索，日历、地图或用户补足细节 |
| “座位照旧” | 平时偏好靠窗 | 用户画像 |
| “选早班机” | 当前可售航班、余票和座位 | 航班系统实时查询 |

一个合理的回答是“我会优先找靠窗座位。上次提到周三上午在南山开会，具体几点开始？我需要给机场到会场的路程留出时间。” 即使记得偏好，Agent 仍可能需要澄清关键事实。

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as Prompt Agent 与记忆工具
    participant M as Memory Store
    participant L as 回答模型
    U->>A: 会话 A，说明靠窗偏好和深圳行程
    A->>M: 确定 scope，取画像并按本轮消息检索
    M-->>A: 已有记忆，也可能为空
    A->>L: 本轮输入和已有上下文
    L-->>A: 比较建议
    A-->>U: 返回本轮回答
    A->>M: 安排普通记忆更新
    Note over M: 等待静默期，提取信息，与已有条目整合
    U->>A: 会话 B，深圳那趟，座位照旧
    A->>M: 同一个库和 scope，读取静态画像
    M-->>A: 通常喜欢靠窗
    A->>M: 用最新消息检索相关记忆
    M-->>A: 上次讨论过深圳行程和南山会议
    A->>L: 当前请求、画像、历史摘要和可用业务数据
    L-->>A: 应用偏好，指出缺少的会议时间
    A-->>U: 个性化回答
```

这张图展示普通对话。明确要求“请记住”或“请忘记”时，工具还提供即时命令，见第 5 节。

## 2. 使用前需要配置什么

### 2.1 一个记忆库，两类模型

Memory Store 是 Foundry 项目里的托管资源。创建时指定聊天模型部署和嵌入模型部署，并决定启用哪些记忆类型、提取重点和保留期限。

| 组件 | 承担的工作 | 在案例中解决的问题 |
|---|---|---|
| 聊天模型（Chat Model） | 理解对话，提取、概括并整合信息 | “平时靠窗”是偏好，“这次靠窗”可能只适用于一趟航班 |
| 嵌入模型（Embedding Model） | 用向量表示语义，支持查找相关内容 | “南山那次出差”和“深圳客户会议”可能相关 |
| Agent 的回答模型 | 结合当前输入、召回内容、指令和工具结果生成答案 | 提醒需确认开会时间，并按偏好推荐座位 |

前两行是建库需要的模型角色。回答模型可以复用同一聊天模型部署。表格不表示每轮必定按顺序执行三次模型调用。

### 2.2 三类信息分开看

| 类型 | 回答的问题 | 可能保存的内容 | 何时有用 |
|---|---|---|---|
| 用户画像 `user_profile` | 这个人通常有什么偏好？ | 出差偏好靠窗，习惯用中文 | 开场就需要个性化时 |
| 聊天摘要 `chat_summary` | 以前谈过什么，进展如何？ | 比较过深圳的两趟航班，尚未订票 | 用户接着旧话题提问时 |
| 流程记忆 `procedural` | 反复做同类任务时习惯怎么做？ | 每次先按到达时间筛选，再按总价列三项供确认 | 再次要求“按老办法整理”时 |

流程记忆通常来自可复用的做法。一次“列三项”未必足以形成稳定流程。它可以帮助组织答案，不能替代企业审批规则或授予工具执行权限。

建库时可用 `user_profile_details` 指导画像提取，例如“保留常用出发地、座位和语言偏好，排除证件号、银行卡号和一次性订单信息”。这是提取指导。应用仍应在提交前过滤不需要存储的数据。

### 2.3 分清会话、用户和记忆条目

| 标识 | 指向 | 什么时候改变 |
|---|---|---|
| Memory Store 名称 | 要读写的记忆库 | 切换应用或明确换库 |
| `scope` | 库中的逻辑分区 | 切换用户或授权分区 |
| `conversation_id` | 当前这一段聊天 | 新开会话 |
| `memory_id` | 一条具体记忆 | 每条记录有自己的标识 |
| `search_id`、`update_id` | 一次检索或更新操作 | 每次请求产生新的操作标识 |

假设周一和周二的会话分别是 A 和 B，但都使用 `travel_store` 和 `tenant7_user42`，就可以检索同一组长期记忆。若直接用会话 ID 当分区，新会话会落入另一个分区。反过来，所有员工共用同一分区会带来隐私风险。

- **托管工具**可以使用 `{{$userId}}`。服务优先取 `x-memory-user-id` 请求头，否则回退到调用方 Microsoft Entra 身份的租户 ID 和对象 ID。后端代表多人调用时，要由可信后端根据已验证的用户身份设置该请求头，避免所有人落入同一个服务身份。
- **直接调用 API** 时，搜索和提取更新都要显式传入 `scope`。对按 `memory_id` 访问单条记录的操作，应用也要检查归属和权限。分区名本身不能证明访问者有权访问。

## 3. 回答之前，为什么要读两次

**第一次读解决“这个人平时有什么习惯”。** 只传库名和 `scope`，省略 `items` 和 `previous_search_id`，取得静态用户画像。用户只说“早上好”时，语义搜索很难从这句话推断出他希望用中文、金额用人民币显示。开场加载画像可以补齐这些背景。

**第二次读解决“这句话与哪段往事有关”。** 传入同一分区和最新消息 `items`，按当前话题查找相关记忆。结果可能包括画像和历史摘要。重复工作流还可以利用已启用的流程记忆。静态和动态描述的是读取方式，与三种内容类型没有一一对应关系。

以下用 Python 异步 SDK 展示等价调用，假设已有授权的 `client`、库名 `store` 和可信分区 `scope`。

```python
from azure.ai.projects.models import MemorySearchOptions

stores = client.beta.memory_stores
profile = await stores.search_memories(name=store, scope=scope)

turn = [{"type": "message", "role": "user",
         "content": "昨天深圳那趟，座位照旧。"}]
related = await stores.search_memories(
    name=store, scope=scope, items=turn,
    options=MemorySearchOptions(max_memories=5),
)
for hit in related.memories:
    item = hit.memory_item
    print(item.kind, item.memory_id)
```

`max_memories=5` 是返回数量上限。下一轮可以把上次的 `search_id` 作为 `previous_search_id` 做增量检索。不要跨用户复用检索标识，也不要假设它能消除所有语义重复。

**最后还需要把结果交给回答模型。** 托管工具负责接入上下文。自行编排时，应用需要合并结果、去重、限制长度，并标明来源。查到了记录却没有传给模型，回答仍可能完全忽略这些信息。

## 4. 回答之后，一句话如何变成长期记忆

### 4.1 普通对话先等待，再处理

使用托管工具时，每次回答结束后，服务都会安排更新。`update_delay` 是等待对话静默的秒数。以设置为 60 秒的同一条更新链为例。

| 相对时间 | 事件 | 对记忆更新的影响 |
|---|---|---|
| 0 秒 | 第一轮回答结束，用户刚说“平时靠窗” | 安排更新 U1，开始等待 |
| 20 秒 | 第二轮回答结束，用户补充“这次带同事，选过道吧” | 新更新 U2 可取代等待中的 U1，重新计时 |
| 50 秒 | 此时另开会话 | 更新可能还没完成，新会话可能读不到这些内容 |
| 80 秒 | 第二轮之后已静默 60 秒 | 可以开始处理 U2，实际完成还需时间 |

延迟有助于把连续补充的信息放在一起处理。自行调用 API 时，可一次提交多轮消息，也可用 `previous_update_id` 衔接上次更新并提交新增消息。若只发送最后一句孤立的“这次选过道”，服务可能缺少区分常规偏好和临时例外的上下文。

### 4.2 提取、整合和保存

1. **提取候选信息。** 根据启用的记忆类型和画像提取指导，识别长期偏好、讨论进度和可复用流程。问候、重复表述或无关细节可能不产生条目。
2. **对照旧记忆。** 例如库里原有“偏好窗边”，这次说“通常要靠窗”，两者可能合并。若说“从今以后改坐过道”，则可能更新原有偏好。
3. **保留适用范围。** “这次坐过道”适合保留在本次行程上下文中。若把它推广成永久偏好，下次出差就会推荐错。具体整合行为随记忆类型和预览版本变化，重要事实应复查。
4. **查看操作结果。** 一次更新可以产生零条或多条 `memory_operations`，包括创建 `create`、更新 `update` 和删除 `delete`。更新请求完成后，还要核对实际变化。

### 4.3 低层 API 如何确认写入

```python
messages = [
    {"type": "message", "role": "user", "content": "我出差通常选靠窗。"},
    {"type": "message", "role": "user", "content": "去深圳这次例外，选过道。"},
]
poller = await stores.begin_update_memories(
    name=store, scope=scope, items=messages, update_delay=0,
)
result = await poller.result()  # 假设本次操作成功完成
for op in result.memory_operations:
    print(op.kind, op.memory_item.memory_id)
```

`update_delay=0` 只取消静默等待，提取与整合仍是长时间运行的操作（LRO）。上面的代码等待成功结果。生产代码还应处理超时、失败和更新被取代的情况。

```mermaid
flowchart LR
    Q["queued 等待中"] --> P["in_progress 处理中"]
    Q --> S["superseded 被后续更新取代"]
    P --> C["completed 已完成"]
    P --> F["failed 失败"]
    S --> T["跟踪 superseded_by 指向的更新"]
    C --> V["检查 memory_operations 并回读"]
```

上图画出常见路径。看到 `superseded` 时先跟踪后继更新，避免盲目重发旧消息。看到 `completed` 后，可另开会话查画像和相关记忆，确认保存的含义正确。

## 5. “记住”“修改”“忘记”分别怎么做

| 目标 | 操作 | 验证依据 |
|---|---|---|
| 从一段普通对话中学习 | 托管工具延迟更新，或应用提交 `begin_update_memories` | 更新状态、实际操作和回读结果 |
| 用户明确说“请记住以后都选过道” | 支持直接命令的 Memory Search Tool 识别后立即处理 | 查看响应输出中的 `memory_command_call`，核对 `arguments.action` 的含义及 `status` |
| 用户明确说“忘记我的座位偏好” | 工具识别后执行 `forget` | 检查命令结果，在新会话验证 |
| 用户在设置页精确修改或删除某一条 | 支持条目管理的 API 按 `memory_id` 更新或删除 | 检查该条目及相关缓存 |
| 管理保留期限 | 创建支持 TTL 的库时配置 `default_ttl_seconds` | 检查建库配置和最后更新时间 |

工具的命令参数可能以 JSON 字符串返回，解析后读取 `action`。只有自然语言回复“好的，我记住了”时，还缺少执行证据。自行接 API 的应用需要实现自己的命令处理，普通的提取调用无法自动获得托管工具的命令回执。

支持 TTL 的库中，`0` 表示不过期。整合更新会刷新最后更新时间，直接要求记住的内容也受 TTL 约束。删除一个记忆条目后，旧会话原文、应用缓存、日志或其他业务系统仍可能保留同一事实。用户要求彻底删除时，要分别核对这些数据来源，并避免从旧消息重新提取。

## 6. Memory 与 Foundry IQ 怎样配合

用户问“深圳出差三天，我上次那个特批还能用吗？餐费能报多少？”此时可以分三步核实。

1. **Memory 提供线索。** 找到曾经提到的审批单号，或上次的出差记录。记忆可能过时，也可能只来自用户自述。
2. **Foundry IQ 查制度。** 按项目的[差旅制度教学示例](./travel-policy.txt)，境内普通标准为每天 120 元，项目特别批准为每天 180 元。
3. **审批系统核实资格。** 确认审批单的员工、项目、日期、适用范围及状态是否覆盖本次深圳出差。

按三天均适用相同标准计算，普通上限为 **360 元**，有效特批上限为 **540 元**。若无法核验，应给出两个条件下的上限并说明欠缺的证据。不能用上次的审批记忆判定这次已经获批。

可配合阅读 [Foundry IQ 查询流程详解](./microsoft-foundry-iq-query-flow.zh-CN.md)。

## 7. 对照项目里的差旅 Agent

本项目的差旅示例通过 Agent Framework 的上下文提供器接入 Memory。它自行控制何时读写，跟给 Prompt Agent 挂载托管工具有几处差别。

| 阶段 | 本地实现 | 对观察结果的影响 |
|---|---|---|
| 初始化 | [setup_foundry_memory.py](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/setup_foundry_memory.py#L61) 获取或创建库，建库定义开启三类记忆。若静态画像为空，提交预设对话，再验证两种检索 | 第一次聊天就能知道员工信息，可能来自预置数据 |
| 分区与开关 | [构造函数](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L632) 使用配置的分区，自动更新默认关闭 | 读取已有记忆不代表每轮都在学习 |
| 回答前 | [before_run](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L739) 检查缓存，按分区取画像，用本次输入中最近最多三条用户消息检索，按内容去重并加入上下文 | “三条”和缓存策略来自示例代码，平台没有要求这种做法 |
| 回答后 | [after_run](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L859) 在启用记忆且自动更新打开时才调用父类更新逻辑 | 构造参数或环境变量 `FOUNDRY_MEMORY_AUTO_UPDATE` 可影响行为，实际运行要看配置 |
| 显式写入 | [remember_messages](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L684) 在 `wait=True` 时跳过静默期，等待提取完成，清除此分区的本地缓存 | 这是应用封装的异步更新方法。需要调用方触发，与托管工具的即时命令是两条路径 |

示例还使用了[共享提供器](./travel-concierge-af/src/agent-framework-agent-with-local-tools-responses/main.py#L880)。扩展到多用户并发场景时，建议让每次请求使用独立、已授权的分区上下文，避免在共享对象上反复修改当前用户。后台更新或其他实例修改记忆后，也需要让旧缓存及时失效。

## 8. 怎样证明跨会话记忆真的生效

在隔离的测试分区里用一条此前不存在的偏好做实验，避免预置画像影响结果。以下是验证方案，未在云端执行。

| 实验 | 操作 | 应观察到的证据 |
|---|---|---|
| 建立基线 | 在 A 分区查询画像和相关记忆 | 确认测试偏好原先不存在 |
| 验证写入 | 在会话 1 说“日常行程请按当地时间显示，并附北京时间”，等待更新 | 观察操作结果或命令回执，再检查条目内容 |
| 验证迁移 | 同一分区开启完全独立的会话 2，不传旧会话消息或上次响应 ID，问“帮我排一下伦敦行程” | 既能找到对应偏好，也能在回答中看到两种时间 |
| 验证隔离 | 换到空白 B 分区，使用相同问题 | B 的检索记录里没有 A 的偏好。即使模型恰好给出两种时间，也要看检索证据 |
| 验证例外 | 在 A 说“这一次只列伦敦时间”，下一次再问其他城市 | 区分本次要求与长期偏好，检查是否误覆盖 |
| 验证遗忘 | 在 A 删除测试偏好，刷新缓存并开新会话 | 检查目标条目、画像、相关检索和回答，排除旧上下文影响 |

**排查顺序**　先确认写入有没有触发，再检查状态和实际条目，接着核对库名、分区、检索输入和缓存，最后检查模型是否拿到并采用了这些信息。这样可以定位问题发生在写入、检索还是生成阶段。

## 官方资料

- [Microsoft Learn · Memory 概念、三类记忆与限制](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/what-is-memory)
- [Microsoft Learn · 创建与使用 Memory](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/memory-usage)
- [分区与用户身份](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/memory-usage#understand-scope) · [托管工具](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/memory-usage#use-memories-via-an-agent-tool) · [低层 API](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/memory-usage#use-memories-via-apis) · [逐条管理](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/memory-usage#manage-memory-items)

预览版的服务能力和各语言 SDK 发布节奏可能不同。本文的增量操作参数与更新状态对照了项目本地 `azure-ai-projects 2.3.0` 的类型定义，直接命令、条目管理和 TTL 以 Microsoft Learn 所述预览接口为准。
