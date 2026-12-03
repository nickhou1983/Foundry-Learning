# Weather Itinerary Copilot Harness（查天气排行程快速入门示例）

本项目是 [Microsoft Foundry Copilot Harness 深度指导手册](../microsoft-foundry-copilot-harness-manual.zh-CN.md#quickstart-weather) 第 7 节配套的可直接部署工程目录，演示如何以**零外部 Project Connection 依赖**构建并部署一个基于 **Copilot Harness（`microsoft_copilot_preview`）** 的智能行程规划 Agent。

## 1. 目录结构

```text
weather-itinerary-harness/
├── azure.yaml                                     # Copilot Harness 声明式服务定义（核心，已挂载 weather-itinerary-planner v1）
├── README.md                                      # 项目使用与部署说明
├── scripts/
│   ├── validate_manifest.py                       # 部署前 azure.yaml 静态契约校验与远端回读校验脚本
│   └── smoke_test_responses.py                    # 部署后双轮 Responses API 实测脚本
└── foundry-skills/
    └── weather-itinerary-planner/
        └── SKILL.md                               # 天气驱动行程编排 Foundry Skill 源码包
```

> **目录命名避坑说明**：在 `azure.ai.agents` 扩展（v1.2.0+）中，若 `project: .` 下存在名为 `./skills/<name>/SKILL.md` 的子目录，部署图构建器（`scanSkillsDir`）会自动将其识别为需要 `host: azure.ai.skill` 同级服务声明的本地包。使用独立 Skill 发布并挂载不可变版本号（`skills: [{name, version}]`）时，建议将本地 Skill 源码存放在 `./foundry-skills/` 等非保留目录名下。

## 2. 核心特性说明

- **免密钥实时天气查询（`openapi`）**：内联 Open-Meteo 免费气象接口（`https://api.open-meteo.com/v1/forecast`，`auth.type: anonymous`，`operationId: get_weather_forecast`），无需配置任何 Project Connection 即可查询全球城市每日最高/最低温度与降水概率。
- **内置 Copilot 沙盒与子智能体分治（`microsoft_copilot_toolset_preview`）**：
  - `subagents: true`：跨多城市（如上海 + 杭州）出差时并行制定分日晴雨备选草案。
  - `filesystem_read: true` / `filesystem_write: true`：将完整行程单持久化到云端沙盒 `itinerary_plan.md`，并在多轮对话中按需读取与增量改签。
  - `shell: false` / `web: false`：遵循最小权限原则关闭不必要的命令执行与重叠搜索工具。

## 3. 快速验证与部署步骤

### Step 1：本地静态校验 `azure.yaml`

在项目根目录下运行校验脚本，确保服务定义符合 Copilot Harness 强 Schema 契约且未混入 Hosted Agent 字段：

```bash
python3 scripts/validate_manifest.py
```

### Step 2：绑定 Foundry 项目环境并声明式部署

参阅官方部署文档 [使用 Azure Developer CLI (azd) 部署 Foundry Agent](https://learn.microsoft.com/azure/ai-foundry/agents/how-to/deploy-agents?view=foundry)：
1. 在当前目录下配置目标 Foundry 项目的 `AZURE_AI_PROJECT_ENDPOINT`、`AZURE_AI_PROJECT_ID` 与 `AZURE_AI_MODEL_DEPLOYMENT_NAME`（如 `gpt-5-mini`）。
2. 执行声明式部署生成新的不可变版本（无需 Docker 或 ACR）。
3. 若需发布或更新 `./foundry-skills/weather-itinerary-planner/SKILL.md`，先将该目录发布为 Foundry Skill 资源并获取不可变版本号（如 `"1"`），然后在 `azure.yaml` 的 `skills:` 块中绑定该版本并部署（预览期需开启环境变量 `AZD_ALPHA_ENABLE_AGENTS_MANAGED_HARNESS=true`）。

### Step 3：运行双轮 Responses API 冒烟实测

配置好 `AZURE_AI_PROJECT_ENDPOINT` 后，运行双轮测试脚本验证“查天气排行程落盘”与“突发暴雨增量改签”：

```bash
python3 scripts/smoke_test_responses.py
```
