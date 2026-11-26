# Microsoft Agent 365 零基础完全指导手册：从看懂概念到落地实操

> **适用读者**：完全没接触过 Microsoft Agent 365 的初学者、准备把 AI Agent 推向生产的开发者，以及负责企业 IT、安全与合规管理的团队成员。  
> **配套阅读**：[Microsoft Foundry 入门手册](./microsoft-foundry-agent-quickstart.zh-CN.md) ｜ [Microsoft Foundry 功能使用手册](./microsoft-foundry-agent-manual.zh-CN.md) ｜ [Microsoft Foundry Copilot Harness 指导手册](./microsoft-foundry-copilot-harness-manual.zh-CN.md) ｜ [示例差旅制度 `travel-policy.txt`](./travel-policy.txt)  
> **时效说明**：本手册基于 **2026 年 11 月** Microsoft Learn 官方文档编写。部分高级能力（如独立 Agent 用户账号、Work IQ MCP、本地影子 AI 发现、部分第三方平台遥测）处于 **Frontier 预览计划**或公开预览阶段，实际界面与可用性取决于租户许可、区域及管理员配置。

---

## 快速导航：你想先了解什么？

| 你的当前疑问 | 对应章节 | 核心收获 |
| --- | --- | --- |
| **「我完全不懂 Agent 365，它到底是干嘛的？」** | [1. 5 分钟建立直觉：把 Agent 当成“数字员工”](#mental-model) | 用“新员工入职”秒懂 Agent 365、10 个核心黑话翻译、与 Foundry/Copilot 的区别 |
| **「我是开发者 / IT 管理员，该走哪条路接入？」** | [2. 角色分工与三种接入路径决策树](#decision-tree) | 分清内置集成、第三方平台同步、SDK 代码改造三条路线，不走弯路 |
| **「Agent 怎么登录？怎么控制它能看谁的数据？」** | [3. 看懂身份与权限：Agent 以谁的名义干活](#identity-model) | 搞懂 Blueprint（岗位模板）、Agent Identity（工牌）、OBO / S2S / 独立账号三种模式 |
| **「管理员在后台具体点哪里、管什么？」** | [4. 管理员实操：M365 管理中心日常治理](#admin-guide) | 许可证门槛、台账巡检、无主 Agent 认领、MCP 工具审批、安全封禁与预算限额 |
| **「我在 Foundry 里做的差旅助手怎么连进 Agent 365？」** | [5. 开发者实操 A：Microsoft Foundry 集成指南](#foundry-integration) | Prompt/Hosted 支持差异、`a365LoggingEnabled` 开关、Autopilot 与数据驻留避坑 |
| **「我自己写代码的 Python/Node/.NET Agent 怎么接入？」** | [6. 开发者实操 B：Agent 365 Skills、SDK 与 CLI](#sdk-cli-guide) | AI 辅助一键接入流程、OpenTelemetry 埋点要求、最新 SDK 包选型（避开弃用包） |
| **「为什么配完了没数据？我接下来该怎么学？」** | [7. 新手高频踩坑速查表与三阶段学习路线](#pitfalls-troubleshooting) | 8 个最常见“静默失效”原因排查 + 从零到一行动清单 |

---

<a id="mental-model"></a>

## 1. 5 分钟建立直觉：把 Agent 当成“数字员工”

### 1.1 一句话搞懂 Microsoft Agent 365

**Microsoft Agent 365 不是用来“训练大模型”或“写提示词”的开发工具，而是企业管理所有 AI Agent 的“人事部 + IT 部 + 保安室 + 财务看板”（官方称为 AI Agent 控制平面与可观测性平台）。**

为什么需要它？想象一下：
- 当你自己在学习目录里用 [`travel-policy.txt`](./travel-policy.txt) 做一个「差旅制度问答助手」时，你只关心**“它回答得准不准”**——这是 **Microsoft Foundry** 或 **Copilot Studio** 解决的问题。
- 但当一家公司里有 **500 个不同团队做的 Agent**（有 Foundry 写的、有 Copilot Studio 拖出来的、有 AWS Bedrock 或 Claude 上的、甚至还有员工自己在电脑上偷偷装的本地 Agent），老板和 IT 部门就会彻底抓瞎：**到底有多少个 Agent 在跑？谁负责？它能不能偷看全公司邮件？员工离职后留下的“野生 Agent”谁来关？每个月烧了多少钱？**

Agent 365 就是用企业原本管“真人员工”的那套成熟工具，把所有“数字员工（Agent）”管起来。

### 1.2 用“真人新员工入职”对照理解 Agent 365

完全不懂技术名词也没关系，直接看这张对照表：

| 企业管理“真人员工”的做法 | 对应的 Agent 365 概念与底层服务 | 解决什么实际问题？ |
| --- | --- | --- |
| **岗位说明书（JD 模板）** | **Agent Blueprint（智能体蓝图）** | 规定“差旅助手”这类岗位默认需要什么工具权限、遵守什么合规要求 |
| **入职办工牌与门禁卡** | **Microsoft Entra Agent ID（智能体身份）** | 给每个运行的 Agent 发唯一身份证，精确限制它能进哪个系统、读哪份数据 |
| **员工花名册与组织架构图** | **Agent Registry（注册表）+ Agent Map** | 在 Microsoft 365 管理中心一张表看清全公司有哪些 Agent、归谁管、连了什么平台 |
| **直属汇报主管** | **Sponsor / Owner（担保人 / 负责人）** | 每个 Agent 必须绑定至少一位真人负责人；人离职变“无主 Agent”时系统会自动告警 |
| **发办公软件与开通邮箱** | **Work IQ MCP 工具 + Agent User（可选）** | 受控允许 Agent 查日历、读邮件、回复 Word 评论，而不是给它最高管理员密码 |
| **保密协议与防泄密检查** | **Microsoft Purview（数据安全与合规）** | 防止 Agent 把工资表、机密合同发给无权限的人，并保留完整审计记录备查 |
| **园区监控与保安巡逻** | **Microsoft Defender + Intune（安全与终端）** | 发现异常工具调用、提示词攻击或员工私装的“影子 AI”，必要时一键封禁拉闸 |
| **工时考勤与部门预算控制** | **Business Value & Cost Management** | 统计多少人在用、跑了多少小时、消耗了多少 Copilot Credits，给部门设花费上限 |

### 1.3 全景架构图：Agent 365 在整个生态中的位置

```mermaid
flowchart TB
    subgraph Build["① 建造层：Agent 在哪里被造出来？（不管在哪造，都能纳管）"]
        M1[Microsoft 平台<br/>Foundry / Copilot Studio / M365 自带 Agent]
        M2[自建代码 Agent<br/>Python / Node.js / .NET<br/>LangChain / Agent Framework / OpenAI SDK]
        M3[外部云与 SaaS 平台<br/>AWS Bedrock / Google Vertex AI<br/>Salesforce / Claude / Databricks / Snowflake]
        M4[员工电脑本地 Agent<br/>如 OpenClaw / 本地 CLI 工具]
    end

    subgraph A365["② 控制平面：Microsoft Agent 365（四大核心支柱）"]
        P1["📋 管理（Management）<br/>统一注册表 Registry · 关系图 Agent Map · 多租户视图"]
        P2["⚖️ 治理（Governance）<br/>上架审批 · 负责人追责 · 策略模板 · MCP 工具管控"]
        P3["🛡️ 安全（Security）<br/>风险评分聚合 · 影子 AI 发现 · 一键封禁隔离"]
        P4["💰 业务价值（Business Value）<br/>活跃度与工时统计 · Copilot Credits 账单与限额"]
    end

    subgraph Infra["③ 企业既有底座：IT 与安全团队熟悉的工具台"]
        E1[Microsoft 365 管理中心<br/>IT 日常审批与全局总览]
        E2[Microsoft Entra<br/>身份认证与条件访问]
        E3[Microsoft Purview<br/>防数据泄漏 DLP 与合规审计]
        E4[Microsoft Defender + Intune<br/>威胁检测与终端策略拦截]
    end

    M1 -->|内置集成 Built-in| A365
    M2 -->|Agent 365 SDK + OpenTelemetry| A365
    M3 -->|连接平台同步 Connected Platforms| A365
    M4 -->|终端发现 Shadow AI| A365

    A365 <--> E1
    A365 <--> E2
    A365 <--> E3
    A365 <--> E4
```

### 1.4 新手必存：10 个核心术语白话词典

以后看微软文档遇到这些英文词，回来查这张表即可：

1. **Tenant（租户）**：你所在公司在微软云里的“独立企业大院”（本质是一个 Microsoft Entra ID 实例）。Agent 365 的一切清点、审批和权限都在这个“大院”范围内生效。
2. **Agent Registry（智能体注册表）**：全公司的 Agent 总台账。不管是微软官方的、合作伙伴买的、自己写的还是从 AWS 同步过来的，都会登记在这里。
3. **Agent Map（智能体地图）**：把台账变成可视化拓扑图，按建造平台分组展示，帮你一眼看出哪些 Agent 缺负责人、哪些有高风险告警。
4. **Agent Identity Blueprint（智能体身份蓝图）**：在 Entra 里登记的“某类 Agent 的标准模板”。它保存凭据（密钥/证书/托管身份联合）和基础权限声明，一个蓝图可以孵化出很多个具体的 Agent 实例。
5. **Agent Identity（智能体身份）**：具体某一个运行中 Agent 的“工牌账号”（Entra 中一种特殊的 Service Principal），支持条件访问、权限授予和单独停用。
6. **Agent User / AI Teammate / Autopilot（独立用户型智能体）**：给需要“像真人同事一样收发邮件、进 Teams 群聊、回 Word 评论”的 Agent 额外配一个带邮箱和许可的 Entra 用户账号（目前需加入 Frontier 预览计划）。在 Foundry 中把这种模式发布出来的数字员工也称为 **Autopilot**。
7. **Sponsor（担保人 / 业务责任人）**：每个蓝图和每个 Agent 身份都必须指定的真人或团队。出安全事件或定期审计时，IT 就找这个人拍板保留还是关停。
8. **Work IQ MCP**：微软提供的统一受管接口（基于 Model Context Protocol），让 Agent 在管理员授权下安全地访问邮件、日历、SharePoint、Teams、Word 等 Microsoft 365 工作数据。
9. **Connected Platforms（连接平台 / 注册表同步）**：免改代码连接外部云（如 Amazon Bedrock、Google Vertex AI、Anthropic Claude 等），只读拉取外部 Agent 名单和运行指标到管理中心。
10. **Frontier Program（前沿预览计划）**：微软的早期预览通道。加入该计划的租户可以提前体验尚未正式全面开放（GA）的新特性（如 Agent User 独立账号、部分第三方遥测、本地影子 AI 拦截等）。

### 1.5 最容易混淆的五组产品：别买错、别用反

| 产品名称 | 一句话定位 | 它与 Agent 365 的关系 |
| --- | --- | --- |
| **Microsoft Foundry** | 面向开发者的企业级 AI 与 Agent **研发、评估和托管工厂** | 你在 Foundry 里开发「差旅助手」；上线后由 Agent 365 做跨部门资产盘点、权限治理和安全监控 |
| **Microsoft Copilot Studio** | 面向业务与 IT 的**低代码 Agent 搭建平台** | 用它搭建的 Agent **天然内置集成** Agent 365，自动进注册表、自动拿 Entra Agent ID、自动上报遥测 |
| **Microsoft 365 Copilot** | 面向员工个人的 **AI 办公助手入口**（Teams/Word/Outlook 里） | 员工在 M365 Copilot 里调用各种 Agent；管理员在背后用 Agent 365 决定哪些 Agent 允许给员工用 |
| **Microsoft 365 Agents SDK** | 用来**编写多渠道对话机器人代码**的框架（管消息收发与会话状态） | 它负责“把对话机器人造出来”；**Agent 365 SDK** 不造机器人，只负责给造好的机器人“加上企业身份、受管工具和审计能力”，两者可搭配使用 |
| **Agent 365 SDK** | 给自建代码 Agent **加装企业治理能力的扩展包** | 只管身份（Identity）、受管工具（Tooling）和通知（Notifications）；可观测性则搭配 **Microsoft OpenTelemetry** |

---

<a id="decision-tree"></a>

## 2. 角色分工与三种接入路径决策树

### 2.1 不同角色在 Agent 365 里分别做什么？

Agent 365 不是某一个人单独用的工具，而是把不同岗位的视角对齐到同一份数据上：

- **业务决策者 / 部门主管**：看使用率、运行时长、Copilot Credits 花费与业务产出；作为 **Sponsor（担保人）** 对本部门 Agent 的合规用途负责。
- **IT 管理员（Microsoft 365 Admin）**：在 Microsoft 365 管理中心审批上架申请、分配谁能用哪个 Agent、处理“无主 Agent”、连接外部云平台、管理允许使用的 MCP 工具。
- **安全与合规团队（SecOps / Compliance）**：在 Entra 配访问控制、在 Purview 配防泄密（DLP）与审计留存、在 Defender 查威胁告警并封禁高危 Agent。
- **开发者 / 制作者（Maker / Developer）**：用 Copilot Studio、Foundry 或自写代码把业务功能做好，并选择合适的方式接入 Agent 365。

### 2.2 开发接入怎么选？先看决策树（千万别一上来就写 SDK！）

微软官方最核心的一条建议是：**先看平台自带的「内置集成」或「连接平台同步」够不够用；如果够用，绝对不需要仅仅为了登记资产而去改代码加 SDK！**

```mermaid
flowchart TD
    Start([我要把一个 Agent 纳入 Agent 365 管理]) --> Q1{这个 Agent 是在哪里构建/运行的？}

    Q1 -->|Copilot Studio / Agent Builder /<br/>M365 官方或已认证伙伴 Agent| Path1["✅ 路径 A：内置集成（Built-in）<br/>零代码！开启租户开关即可自动进注册表与监控"]

    Q1 -->|Microsoft Foundry| Q2{是哪种 Foundry Agent？}
    Q2 -->|Prompt Agent| Path1F["✅ 路径 A：内置集成<br/>发布即同步注册表；租户授权后自动采集活动数据"]
    Q2 -->|Hosted Agent| Q2H{是否用了官方托管库？<br/>azure-ai-agentserver-core 等}
    Q2H -->|是，且只需注册表+基础追踪| Path1FH["✅ 内置同步 + 自动导出遥测<br/>若需发布为独立账号 Autopilot 则创建时配置身份"]
    Q2H -->|否，或需代码级控制 Work IQ / 通知| Path3

    Q1 -->|托管在第三方云平台<br/>AWS Bedrock / Google Vertex AI /<br/>Salesforce / Claude / Databricks 等| Q3{只需要盘点资产与看运行遥测，<br/>还是需要改代码调 M365 数据？}
    Q3 -->|只需资产盘点、风险可见与监控| Path2["✅ 路径 B：连接平台同步（Registry Sync）<br/>免改代码！管理员在后台配只读连接并手动同步"]
    Q3 -->|需要 Entra Agent 身份、调 Work IQ<br/>或收发 Teams/邮件通知| Path3

    Q1 -->|自己写代码并自行托管<br/>Python / Node.js / .NET<br/>LangChain / OpenAI SDK / CrewAI 等| Path3["🛠️ 路径 C：Agent 365 SDK + Microsoft OpenTelemetry<br/>用 Agent 365 Skills 或 CLI 注册蓝图并按需加装能力"]
```

### 2.3 三种接入机制能力对比表

| 对比维度 | 路径 A：内置集成（Built-in） | 路径 B：连接平台同步（Registry Sync） | 路径 C：Agent 365 SDK + OpenTelemetry |
| --- | --- | --- | --- |
| **适用对象** | Copilot Studio、Foundry、Agent Builder、已集成合作伙伴 Agent | Amazon Bedrock、Google Vertex AI、Salesforce Agentforce、Databricks Genie、Anthropic Claude、Oracle、Snowflake | 任何基于 Python / Node.js / .NET 框架自建自托管的 Agent |
| **是否需要改代码** | **否**（仅需租户与资源层开启配置） | **否**（管理员配置源平台 API 凭据） | **是**（可借助 AI 编码助手的 Skills 自动改） |
| **进入资产注册表** | 自动进入 | 管理员点击 **Sync agents** 手动同步进入 | 注册 Blueprint 与 Agent Identity 后进入 |
| **运行时遥测监控** | 平台原生打通（满足许可与同意前提） | 从源平台已有日志桶只读拉取（各平台支持度不同） | 通过 **Microsoft OpenTelemetry Distro** 上报 |
| **代码级调用 Work IQ / 收发 M365 通知** | 视所属平台原生连接器支持而定 | **不支持**（纯只读纳管，不改变源 Agent 能力） | **完整支持**（按需选配身份、工具、通知模块） |

---

<a id="identity-model"></a>

## 3. 看懂身份与权限：Agent 到底“以谁的名义”干活？

很多初学者第一次接触企业级 Agent 时最容易懵的地方就是“身份”。只要用我们熟悉的**「差旅制度与报销助手」**想明白三个问题，你就彻底懂了。

### 3.1 Entra Agent ID 的三层对象模型

在传统开发里，一个应用通常只有一个 App Registration。但在 Agent 365 中，微软通过 **Microsoft Entra Agent ID** 设计了更安全的**“1 个模板 → 多个实例”**三层结构：

```mermaid
flowchart LR
    BP["📘 1. Agent Identity Blueprint（蓝图模板）<br/>· 存放共享凭据（推荐托管身份联合/证书）<br/>· 声明基础权限与验证发布者<br/>· 支持跨租户分发"]
    ID1["🪪 2a. Agent Identity（研发部差旅助手）<br/>· 独立 Object ID 与 Sponsor（张三）<br/>· 仅在本租户内签发令牌"]
    ID2["🪪 2b. Agent Identity（销售部差旅助手）<br/>· 独立 Object ID 与 Sponsor（李四）<br/>· 可单独追加部门专属权限或单独封禁"]
    USR["👤 3. Agent's User Account（可选独立用户账号）<br/>· 仅在需要专属邮箱 / OneDrive / Teams 在线状态时创建<br/>· 1 对 1 绑定某个 Agent Identity（Frontier 预览）"]

    BP -->|1 对多创建与统一管控| ID1
    BP -->|1 对多创建与统一管控| ID2
    ID2 -.->|按需可选（0 或 1 个）| USR
```

**为什么要这么设计？（三个工程好处）**
1. **一键批量止损**：如果某类差旅助手的底层框架曝出漏洞，管理员只要在 Blueprint（蓝图）层撤销权限或应用条件访问策略，所有由它孵化出来的 Agent 实例同时受控。
2. **凭据不散落**：具体运行的 `Agent Identity` 本身不存密码，而是通过所属 `Blueprint` 上的凭据（强烈推荐 Azure 托管身份联合凭据 Federated Identity Credentials，零密码泄露风险）换取自己的令牌。注意：**同一个蓝图下的实例共享凭据边界**，不能把安全等级完全不同的两个业务混用同一个蓝图。
3. **不支持人类 MFA，改用条件访问**：Agent 没有手机收短信或按指纹，因此不能对 Agent 开人类多因素认证（MFA），而是用 **Entra 条件访问策略（Conditional Access）** 来限制它的访问条件和风险级别。

> **关键提醒**：在蓝图上“声明（Declare）”需要某项权限，**不等于已经拥有该权限**！必须由管理员执行 **Admin Consent（管理员同意授权）** 后才会真正生效；此外，Azure 资源的 RBAC 角色（如读某个存储桶）不能赋给蓝图，必须直接赋给具体的 `Agent Identity`。

### 3.2 三种运行执行模式：OBO vs S2S vs Agentic-User

同样是「差旅助手」，干不同的活，必须选对不同的身份模式：

| 执行模式 | 白话解释：以谁的名义干活？ | 差旅助手典型场景 | 权限类型与令牌主体（Subject） | 特殊限制与必知点 |
| --- | --- | --- | --- | --- |
| **OBO**<br/>*(On-Behalf-Of，代表用户)* | **“员工让我帮他查他自己的东西”**——有真人在聊天窗口登录，Agent 替该员工跑腿 | 员工小王问：“结合我上周的出差日历，算算餐补上限” → Agent 只能读小王看得到的日历，绝看不到老板的日历 | **委托权限（Delegated）**<br/>主体 = 登录员工小王；执行者（Actor）= Agent 身份 | **调用 Work IQ MCP 访问 M365 数据必须用此委托模式！** |
| **S2S**<br/>*(Service-to-Service，服务对服务)* | **“半夜没人登录，系统定时让我在后台干活”**——纯后台服务身份 | 每天凌晨 2 点自动扫描数据库里超过 25 天还没交发票的差旅单，生成统计报表 | **应用权限（Application）**<br/>主体 = Agent 身份自己（无人类用户上下文） | 权限范围通常较大，务必按最小权限严格收敛，不能直接用于需要个人委托上下文的 Work IQ 工具 |
| **Agentic-User**<br/>*(独立用户账号 / AI Teammate)* | **“我是公司正式聘请的数字专员，有自己的工号和邮箱”** | 员工写报销说明 Word 文档时，直接在评论区 `@差旅审计专员 帮我核对第 2 条`，或直接给它发邮件抄送行程单 | **独立 Entra 用户账号**<br/>执行用户 = Agent 专属用户账号；背后仍关联注册的 Agent Identity | **目前仅限加入 Frontier 预览计划的租户**；需为该账号分配相应许可证 |

---

<a id="admin-guide"></a>

## 4. 管理员实操指南：在 Microsoft 365 管理中心管好所有 Agent

如果你是企业管理员（或想了解管理员视角下 Agent 365 长什么样），日常工作都在熟悉的 **[Microsoft 365 管理中心](https://admin.cloud.microsoft/)** 左侧导航栏的 **Agents（智能体）** 菜单下完成。

### 4.1 正式启用前的三道准备门槛

1. **核对许可证（极其关键！）**
   - **独立购买**：Microsoft Agent 365 商业版（美国官网标价 **$15 / 用户 / 月，按年付费**）。
   - **套件包含**：包含在 **Microsoft 365 E7** 套件中；官方建议搭配 Microsoft 365 E5 安全合规底座以发挥完整能力。
   - **新手头号大坑**：光把许可证买进租户账单里没用，**必须至少把 Microsoft Agent 365（或 M365 E7）许可证实际分配（Assign）给租户里的至少 1 名用户**，否则发往 Agent 365 的遥测数据会被静默丢弃！
2. **分配最小管理角色（不要人人都给 Global Admin）**

   | Entra 管理员角色 | 看概览洞察与组织统计 | 看 Agent 注册表详情 | 审批、安装、修改配置与治理操作 | 适用人群建议 |
   | --- | :---: | :---: | :---: | --- |
   | **AI Administrator（AI 管理员）** | ✔ | ✔ | ✔ | **日常管理首选角色**（拥有租户级 AI 与 Agent 治理权限，且无需全局最高权限） |
   | **Global Administrator（全局管理员）** | ✔ | ✔ | ✔ | 仅用于首次接受服务条款、紧急恢复或高敏 OAuth 授权 |
   | **Security Administrator / Security Reader** | ✔ | ✔ | ✖ | 安全运营团队查风险与告警 |
   | **Global Reader / AI Reader** | ✔ | ✔ | ✖（工具与设置只读） | 审计人员、管理层只读巡检 |

3. **首次激活与同意条款**
   - 由 **Global Administrator** 登录 Microsoft 365 管理中心，选择允许访问的用户/组并**同意 Agent 365 服务条款（Terms of Service）**。在完成这一步前，哪怕 Azure 上把日志开关全打开，Agent 365 也不会摄入任何数据。

### 4.2 日常治理四步标准动作

#### 第一步：看全局体检报告（`Agents` → `Overview`）
打开后重点盯三件事：
- **待办治理动作（Critical actions）**：有没有员工或开发团队提交待审批的上架请求（Pending requests）？有没有因为员工离职而变成**无主状态（Ownerless agents）**的孤儿 Agent？（发现无主 Agent 可立即指派新负责人或停用）。
- **近 30 天使用趋势与平台分布**：看清哪些 Agent 真有人用、哪些是僵尸资产。（注：Overview 卡片默认只展示使用最多的前 5 个平台，看全量请进 Registry；目前草稿态 Draft Agent 仅支持显示来自 Copilot Studio 的草稿）。

#### 第二步：查总台账与影子 AI（`Agents` → `All Agents` / `Agent Map` / `Shadow AI`）
- 在注册表里统一查看微软官方 Agent、合作伙伴一键部署的 Agent、内部团队用 Foundry / Copilot Studio 开发的业务 Agent（如 `Foundry LOB`、`MCS DA`、`MCS CEA`）。
- 打开 **Agent Map** 可视化查看跨平台分布和异常高亮。
- 若租户加入了 Frontier 预览并配合 Microsoft Defender 与 Intune，还可在 **Shadow AI（影子 AI）** 页面发现员工在 Windows/macOS 电脑上私自运行的本地 Agent（如 OpenClaw，后续逐步扩展到各类本地编码 CLI Agent），并通过 Intune 下发策略阻断违规运行方式。

#### 第三步：管好 Agent 能调的工具（`Agents` → `Tools`）
Agent 之所以有风险，是因为它能调工具改数据。管理员在 `Tools` 页面集中管控所有 MCP（Model Context Protocol）服务器：
- **认准新一代标准 `Work IQ MCP`**：微软提供一个统一的 Work IQ MCP 端点（内含 10 个通用动态工具），让 Agent 在受控前提下访问邮件、日历、SharePoint、Teams 等数据。
- **避开旧版遗留工具**：管理中心或文档里可能还能看到按单个应用拆分的旧版微软托管 MCP（如单独的 `Mail`、`Calendar`、`SharePoint`、`Teams`、`Word` MCP）。微软明确标注这些仅作向后兼容与测试保留，**所有新项目一律使用 `Work IQ MCP` 或 Copilot Studio 内置的 `Work IQ`，不要在生产新项目中选用旧版单应用 MCP**。
- **纳管自建工具（BYO MCP）**：企业内部开发的远程 MCP 服务器可通过 Bring-Your-Own 流程登记到 Tools 注册表，实现细粒度到“允许/封禁某一个具体工具函数”的管控。

#### 第四步：接入外部第三方云平台（`Agents` → `All Agents` → `Connected platforms`）
如果公司同时在用 AWS 或 Google Cloud，管理员可点击 **+ Connect a platform** 建立连接：
- **目前已支持同步的平台**：Amazon Bedrock、Google Vertex AI、Salesforce Agentforce、Databricks Genie、Anthropic Claude（Managed Agents）、Oracle Generative AI Agents（遥测即将推出）、Snowflake Cortex（遥测即将推出）。
- **必须向业务方讲清楚的 4 条真实边界**：
  1. **只读安全设计**：Agent 365 绝不会去源平台调用、运行或修改你的外部 Agent（除非你额外授予了可选的删除权限并由管理员手动移除）。它只是去源平台已有的日志存储（如 S3、BigQuery）只读拉取清单与指标（注意源云厂商可能会对日志查询收取少量存储/查询费）。
  2. **手动同步**：目前**不支持定时自动同步**，源平台新增或下线 Agent 后，管理员需在页面点击 **Sync agents** 手动刷新；源平台删掉的 Agent 也不保证自动从注册表消失，需核对清理。
  3. **凭据要求**：目前连接外部平台使用 API Key / Secret / 私钥等密钥凭据（加密存储），暂不支持跨云无密钥联合身份（Workload Identity Federation）。
  4. **网络白名单**：如果外部云开了 VPC / IP 防火墙限制，必须放行 Agent 365 的 5 个固定出站 IP（`72.154.8.217/32`、`48.209.192.194/32`、`57.155.165.63/32`、`4.251.34.38/32`、`72.153.6.64/32`），否则即使密钥填对也会报认证失败。

### 4.3 安全联动与花费封顶

- **安全三件套联动**：在 Agent 详情里直接汇聚来自 **Entra**（过度授权风险）、**Purview**（敏感数据接触与防泄漏策略命中）和 **Defender**（异常行为与实时威胁拦截）的风险信号。一旦发现某个 Agent 行为可疑，管理员可立即点击 **Block（封禁）** 先断网止血，再交由安全团队调查。
- **算清经济账（Business Value & Copilot Credits）**：按用户、部门组、单个 Agent 查看运行时长和 **Copilot Credits** 消耗量，并为特定部门或用户组设置消费上限（Spending limits），防止某个循环失控的 Agent 一夜刷爆账单。

---

<a id="foundry-integration"></a>

## 5. 开发者实操指南 A：将 Microsoft Foundry 差旅助手接入 Agent 365

如果你已经按本目录的 [《Microsoft Foundry 入门手册》](./microsoft-foundry-agent-quickstart.zh-CN.md) 用 `travel-policy.txt` 创建了 `travel-policy-prompt`（Prompt Agent）或 Python 版 Hosted Agent，下面是把它们接入 Agent 365 的完整方法。

### 5.1 Foundry 两类 Agent 的支持能力对照

| Foundry Agent 类型 | 自动同步到 Agent 365 注册表 | 发布为独立身份 Autopilot | 运行时活动遥测采集（Activity Telemetry） |
| --- | :---: | :---: | --- |
| **Prompt Agent**（如 `travel-policy-prompt`） | ✅ 发布即自动出现 | ❌ 不支持 | ✅ 满足许可与资源开关后**平台自动上报** |
| **Hosted Agent**（自定义代码容器） | ✅ 发布即自动出现 | ✅ 支持创建 Autopilot 蓝图并供员工在 Teams 中“聘用”实例 | 使用官方托管库（`azure-ai-agentserver-core` 或 `agent-framework-foundry-hosting`）时随资源开关自动导出；自建非托管库代码则需集成 SDK / OpenTelemetry 并授予权限 |

> **什么是 Foundry 里的 Autopilot？**  
> 普通 Agent 往往在员工提问时才被动响应；而基于 Hosted Agent 创建的 **Autopilot** 在创建时（注意：**必须在创建时指定，不能等发布时后补**）就会配置独立的 Entra Agent User 身份。管理员审批通过后，业务人员可以在 Teams 等界面从该蓝图“雇佣（Hire）”一个专属的数字助理实例，让它以自己的独立身份主动推进工作。

### 5.2 检查并控制 Foundry 向 Agent 365 发送数据

当你的 Entra 租户启用了 Agent 365 且管理员同意服务条款后，同一租户下的 Foundry 资源（`Microsoft.CognitiveServices/accounts`）默认会将 `a365LoggingEnabled` 设为 `true`。**注意：只有同时满足「租户有有效许可 + 管理员已同意条款 + `a365LoggingEnabled=true`」三个条件，数据才会真正流入 Agent 365。**

该开关作用于**整个 Foundry 资源级别**（旗下的所有 Project 和 Prompt Agent 统一继承，不支持只关某一个单 Agent）：

```bash
# 1. 查看当前 Foundry 资源的 Agent 365 状态（观察 a365LoggingEnabled 与只读状态 a365Status）
az resource show \
  --resource-group <你的资源组名> \
  --name <你的Foundry资源名> \
  --resource-type Microsoft.CognitiveServices/accounts \
  --api-version 2026-03-15-preview \
  --query "{loggingEnabled: properties.a365LoggingEnabled, status: properties.a365Status}"

# 2. 如果某套高敏实验环境因数据合规要求不想上报到 Agent 365，可按资源显式关闭（Opt-out）：
az resource update \
  --resource-group <你的资源组名> \
  --name <你的Foundry资源名> \
  --resource-type Microsoft.CognitiveServices/accounts \
  --api-version 2026-03-15-preview \
  --set properties.a365LoggingEnabled=false
```

### 5.3 两个极易忽略的生产环境要求

1. **VNet 防火墙白名单**：如果你的 Hosted Agent 运行在受企业防火墙管控的虚拟网络（VNet）中，必须允许向 **`agent365.svc.cloud.microsoft` 的 TCP 443 端口**发起出站连接，否则追踪遥测无法送达（或者将该资源的 `a365LoggingEnabled` 设为 `false`）。
2. **跨区域数据驻留差异（Data Residency）**：
   - **Microsoft Foundry** 的数据（模型部署、会话、原始日志）存在你创建资源时选的 **Azure 区域**（例如 `East US` 或 `Sweden Central`）；
   - **Microsoft Agent 365** 的清单、分析与治理数据则存在 **Microsoft Entra 租户归属的地理区域**。
   - 如果公司合规制度严禁某个特定地区项目的活动元数据跨区流向总部租户所在地，请使用上面的 `a365LoggingEnabled=false`（或通过 Azure Policy 在订阅级强制拦截）将该 Foundry 资源排除。

---

<a id="sdk-cli-guide"></a>

## 6. 开发者实操指南 B：用 Agent 365 Skills、SDK 与 CLI 改造自建代码 Agent

假设你没有把差旅助手托管在 Foundry 上，而是自己用 **Python + LangChain / Microsoft Agent Framework**、**Node.js + OpenAI / Claude SDK** 或 **C# (.NET)** 写了一个独立运行的服务，想让它拥有 Entra Agent 身份、调用受管的 Work IQ 查员工出差日历、并把每次调用记录送进管理中心与 Defender——这就轮到 **Agent 365 Skills + SDK + Microsoft OpenTelemetry** 上场了。

### 6.1 先立规矩：Agent 365 SDK 管什么、不管什么？

```text
┌─────────────────────────────────────────────────────────────────────────┐
│ 企业治理增强层：Agent 365 SDK（身份/工具/通知） + Microsoft OpenTelemetry │  ← Agent 365 提供的“企业外骨骼”
├─────────────────────────────────────────────────────────────────────────┤
│ 你的业务逻辑层：差旅制度核验规则、提示词、状态流转（你自己的代码）        │  ← 你继续完全掌控
├─────────────────────────────────────────────────────────────────────────┤
│ 智能体框架与模型层：Agent Framework / LangChain / OpenAI / Claude 等     │  ← SDK 绝不替你选模型或跑循环
├─────────────────────────────────────────────────────────────────────────┤
│ 托管基础设施层：Azure / AWS / GCP / 本地机房                             │  ← SDK 绝不限制你部署在哪朵云
└─────────────────────────────────────────────────────────────────────────┘
```

> ⚠️ **重大避坑警告（新老版本交替）**：  
> 你在 PyPI、npm 或 NuGet 搜索时，会看到名字里带 `observability` 的旧包（如 `microsoft-agents-a365-observability-*`、`@microsoft/agents-a365-observability`、`Microsoft.Agents.A365.Observability`）。**微软官方已将这些旧可观测性包全部标记为已弃用（Deprecated）！**  
> **新项目铁律**：
> - **身份、受管工具、通知** → 继续使用现行的 **Agent 365 SDK**（`runtime`、`tooling`、`notifications` 系列包）；
> - **可观测性埋点与遥测上报** → 一律使用全新的 **Microsoft OpenTelemetry Distro**！

### 6.2 最推荐的新手做法：用 `Agent 365 Skills` 让 AI 编码助手带你配

微软现在提供了官方的 **Agent 365 Skills**，你**不需要手工背诵繁琐的 CLI 参数或从零抄写样板代码**——直接在 GitHub Copilot CLI、VS Code Agent 模式或 Claude Code 中安装技能包，用自然语言说出目标，AI 助手就会自动检查环境、安装/更新 `a365` CLI、注册蓝图并修改你的项目代码。

#### 前置准备检查
- 已有能正常运行的 Python、Node.js 或 .NET 智能体项目（先确保你自己的差旅助手本地能跑通）。
- 已安装 GitHub CLI（`gh`）和 .NET 8.0+（供底层 `a365` CLI 运行）。
- 登录账号拥有租户的 `Agent ID Developer`（配合管理员完成 OAuth 授权同意）或 `Global Administrator`，且拥有可用的 Azure 订阅。
- 按你打算启用的能力核对租户许可：
  - 仅注册 **Identity（身份）**：租户启用 Agent 365 即可，无需额外付费席位；
  - 启用 **Observability（可观测性）**：租户内至少 1 名用户已分配 **Agent 365** 或 **M365 E7** 许可；
  - 启用 **Work IQ 工具**：需要 **Microsoft 365 Copilot** 许可（且必须走 OBO 委托模式 + 管理员同意权限）；
  - 启用 **Notifications（收发邮件/Word 评论/Teams 通知）**：需要 Agent User 独立账号（仅限 **Frontier 预览计划**租户）。

#### 六步对话式接入流程

**第 1 步：一行命令安装官方技能包（安装后重启你的编码助手）**
```bash
gh skill add microsoft/agent365-skills
```

**第 2 步：环境检测与项目初始化（触发 `a365-setup`）**  
在你的差旅助手代码目录打开编码助手（确保处于允许执行终端命令的 Agent 模式），输入：
```text
set up this project for Agent 365
```
助手会自动识别你的语言栈，引导你选择路线：
- **Standard agent（标准智能体，绝大多数场景选这个）**：不需要专属邮箱账号，进一步选择用 **OBO**（代表登录员工查个人差旅）还是 **S2S**（纯后台任务），并自动生成 `a365.generated.config.json`。
- **AI teammate（数字队友，需 Frontier 预览）**：需要专属用户账号与邮箱，需提供 `a365.config.json`。

**第 3 步：在 Entra 中注册蓝图与智能体身份**
- 若走 **Standard agent** 路线（触发 `make-a365-agent`），输入：
  ```text
  register this agent with Agent 365
  ```
  完成后，你的差旅助手就在 Entra 里拥有了正式的 `Blueprint` 和 `Agent Identity`，出现在管理中心资产目录中。
- 若走 **AI teammate** 路线（触发 `make-ai-teammate`），输入：
  ```text
  add messaging and notifications to this agent
  ```

**第 4 步：接入 OpenTelemetry 可观测性（触发 `instrument-observability`）**
```text
add observability to this agent
```
完成后运行一次测试对话，调用链 Span 就会同步送往 Microsoft 365 管理中心、Microsoft Defender 和 Microsoft Purview。
> **核心技术细节**：在根层级必须生成有效的 **`invoke_agent` 根 Span**（所有大模型推理和工具调用都嵌套在它里面）。如果没有这个根 Span，即使接口返回 `HTTP 200`，管理中心和 Purview 面板里也看不到记录！

**第 5 步（按需）：连接受管的 Microsoft 365 办公数据（触发 `add-workiq-tools`）**  
如果你的差旅助手采用 **OBO 委托模式**，需要读取员工的 Outlook 出差邮件和日历来核对行程单，输入：
```text
wire up Work IQ Mail and Calendar
```
提醒管理员为对应的 Work IQ MCP 服务器完成 OAuth 权限同意后，Agent 即可在企业策略护栏内安全调用这些工具。

**第 6 步（按需可选）：加装 Purview 防数据泄漏检查与代码预检**
- 如需在提示词发给大模型前先经过 Purview DLP 敏感信息拦截（需租户开通 Purview DLP for AI），输入：`add Purview DLP to this agent`。
- 上线部署前，让编码助手执行完整静态体检：
  ```text
  validate this Agent 365 integration
  ```

### 6.3 进阶参考：手动使用 `a365` CLI 与现行 SDK 包速查

如果你正在编写 CI/CD 自动化流水线，或者不方便使用 AI 编码助手，也可以直接安装并调用底层的 **Agent 365 CLI**：

```bash
# 安装跨平台全局命令行工具（需先安装 .NET 8.0+）
dotnet tool install --global Microsoft.Agents.A365.DevTools.Cli

# 验证安装并查看完整子命令（setup / develop / develop-mcp / publish / logs / cleanup 等）
a365 -h

# 升级到最新版本
dotnet tool update --global Microsoft.Agents.A365.DevTools.Cli
```

> **批量纳管提示**：如果公司一次性要把几十上百个存量 Agent 批量导入，不要手工逐个敲 CLI，直接使用官方提供的 **Bulk Agent 365 Onboarding PowerShell 脚本**，通过填好一张 CSV 表格即可批量创建蓝图、身份和注册项。

#### 各语言现行有效 SDK 包清单（切勿混入已弃用的 `observability` 旧包）

| 语言生态 | 现行有效核心包（按需选用） | 框架工具扩展包示例（用于挂载受管 MCP） | 可观测性方案 |
| --- | --- | --- | --- |
| **Python (PyPI)** | `microsoft-agents-a365-runtime`<br/>`microsoft-agents-a365-tooling`<br/>`microsoft-agents-a365-notifications` | `microsoft-agents-a365-tooling-extensions-agentframework`<br/>`...-azureaifoundry` / `...-openai` / `...-semantickernel` / `...-googleadk` | **Microsoft OpenTelemetry Distro**（弃用一切 `microsoft-agents-a365-observability-*`） |
| **Node.js (npm)** | `@microsoft/agents-a365-runtime`<br/>`@microsoft/agents-a365-tooling`<br/>`@microsoft/agents-a365-notifications` | `@microsoft/agents-a365-tooling-extensions-langchain`<br/>`...-openai` / `...-claude` | **Microsoft OpenTelemetry Distro**（弃用一切 `@microsoft/agents-a365-observability*`） |
| **.NET (NuGet)** | `Microsoft.Agents.A365.Runtime`<br/>`Microsoft.Agents.A365.Tooling`<br/>`Microsoft.Agents.A365.Notifications` | `Microsoft.Agents.A365.Tooling.Extensions.AzureAIFoundry`<br/>`...SemanticKernel` | **Microsoft OpenTelemetry Distro**（弃用一切 `Microsoft.Agents.A365.Observability*`） |

---

<a id="pitfalls-troubleshooting"></a>

## 7. 新手高频踩坑速查表与三阶段学习路线

### 7.1 八大高频“为什么没效果”排障表

| 序号 | 遇到的怪现象 | 90% 的真实原因 | 一步到位解决办法 |
| :---: | --- | --- | --- |
| **1** | 代码跑通了、遥测上报返回 `HTTP 200`，但管理中心、Defender、Purview 里全是一片空白 | ① 租户虽然买了 Agent 365 许可，但**没分配给任何一个具体用户**；或 ② 追踪链路最外层缺少有效的 **`invoke_agent` 根 Span** | ① 去 M365 管理中心把许可证至少分配给 1 个真实账号；② 用校验器检查 OpenTelemetry 根 Span 是否为标准 `invoke_agent` |
| **2** | Foundry 资源上 `a365LoggingEnabled` 明明是 `true`，Agent 365 里却收不到任何活动数据 | 租户没有有效许可证，或 **Global Admin 还没在管理中心点同意服务条款**（此时 `a365Status` 会显示 `NotLicensed` 或未激活） | 先由全局管理员登录 M365 管理中心完成首次激活与条款同意，再跑 `az resource show` 核对 `a365Status == Enabled` |
| **3** | 想在 S2S（后台无用户模式）下直接调用 `Work IQ MCP` 读邮件/日历报错或被跳过 | **Work IQ 工具强依赖委托权限（OBO 用户上下文）**，不支持纯后台无用户 S2S 模式 | 涉及个人办公数据协同的场景改为 OBO 模式，或在 Frontier 预览下评估具备独立用户身份的 AI Teammate |
| **4** | 在配置 CLI 时填了应用 ID 却一直报找不到应用或认证错误 | 把 Entra 企业应用在本租户里的 **Object ID（对象 ID）** 当成了 **Application (client) ID（客户端 ID）** | 微软托管的 `Agent 365 CLI` 固定客户端 ID 为 `f54280f4-395e-4ea8-9e48-bf2d4952aa14`，切勿填成 Object ID |
| **5** | 连接 AWS Bedrock / Google Cloud 时确认密钥 100% 正确，但仍提示 `Authentication failed` | 源云平台开了 VPC Service Controls 或 IP 网络限制，拦截了微软同步服务请求 | 在源云平台安全策略中放行 Agent 365 的 **5 个固定出站 IP 地址**（见第 4.2 节） |
| **6** | 听说接入了 Agent 365 就安全了，于是把差旅报销“直接打款接口”放心交给大模型自己判断 | **混淆了“平台安全治理”与“业务逻辑正确性”**——Agent 365 能防身份越权、防敏感词外泄、做行为审计，但不会替你写“超过 120 元不准报销”的业务代码 | 金额校验、审批流校验必须按 [Foundry 手册](./microsoft-foundry-agent-manual.zh-CN.md) 写在确定性后端代码或审批工作流里；高风险写操作加上人工确认 |
| **7** | 在 AWS Bedrock 里删掉了一个旧测试 Agent，但 M365 管理中心注册表里它还在 | Connected Platforms 目前采用**手动同步**，且**不保证自动对账删除（Deletion reconciliation）**已移除的外部 Agent | 每次源平台变更后手动点击 **Sync agents**，对已废弃的外部记录由管理员在注册表中手动清理 |
| **8** | 以为买了 $15/用户/月的 Agent 365 许可，跑大模型和云容器就全免费了 | **混淆了“治理控制平面许可”与“底层算力/模型消费”** | Agent 365 许可覆盖治理、安全联动与可观测性控制平面；Foundry 的模型 Token、向量检索、容器计算或 Copilot Credits 仍按各自计费规则结算 |

### 7.2 给零基础读者的三阶段循序渐进路线

如果你今天是第一次听说 Agent 365，**千万不要第一天就去配跨云同步、写自定义 OpenTelemetry 和配 Purview DLP**。按下面三步走最轻松：

1. **第一阶段（先把一个 Agent 做出来，0 负担）**
   - 先暂时忘掉 Agent 365，按本目录的 [《Microsoft Foundry 入门手册》](./microsoft-foundry-agent-quickstart.zh-CN.md) 把基于 `travel-policy.txt` 的差旅问答助手跑通，理解“模型 + 指令 + 知识检索 + 函数工具”是怎么工作的。
2. **第二阶段（体验“免代码纳管”的管理员视角）**
   - 在拥有测试许可的 Microsoft 365 租户中，把你在 Foundry（或 Copilot Studio）里做好的差旅助手发布出来。
   - 用 `AI Administrator` 账号登录 [Microsoft 365 管理中心](https://admin.cloud.microsoft/) → 打开 **Agents > Overview** 和 **All Agents**，亲眼看看你的差旅助手是怎么出现在注册表里、谁是它的 Owner、以及怎么控制哪些同事能看到它。
3. **第三阶段（进阶代码级企业集成）**
   - 当你需要把自建 Python / Node.js / .NET 智能体接入企业环境，或者需要让它通过受管 `Work IQ MCP` 读取员工日程邮件时，安装 `gh skill add microsoft/agent365-skills`，跟着第 6.2 节的 6 条提示语一步步为它穿上“企业级身份与可观测性盔甲”。

---

## 附录：官方权威文档速查链接

- **全局概念与定价**：[Microsoft Agent 365 官方文档首页](https://learn.microsoft.com/en-us/microsoft-agent-365/) ｜ [产品概览](https://learn.microsoft.com/en-us/microsoft-agent-365/overview) ｜ [方案与定价](https://www.microsoft.com/en-us/microsoft-agent-365#plans-and-pricing)
- **管理员手册**：[管理中心 Agent 概览](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-365-overview) ｜ [管理员角色与权限](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/agent-roles-perms) ｜ [连接第三方平台](https://learn.microsoft.com/en-us/microsoft-agent-365/admin/connected-platforms) ｜ [MCP 工具选项详解](https://learn.microsoft.com/en-us/microsoft-agent-365/tooling-servers-overview)
- **Foundry 专项集成**：[Foundry 与 Agent 365 集成概览](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/agent-365-integration) ｜ [配置 Foundry 数据采集开关](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/configure-agent-365-data-collection)
- **开发者 SDK 与 CLI**：[选择集成路径](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/choose-integration-option) ｜ [智能体身份模型详解](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/identity) ｜ [快速入门：连接现有 Agent](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/get-started) ｜ [SDK 总览](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/agent-365-sdk) ｜ [CLI 安装与参考](https://learn.microsoft.com/en-us/microsoft-agent-365/developer/agent-365-cli)
