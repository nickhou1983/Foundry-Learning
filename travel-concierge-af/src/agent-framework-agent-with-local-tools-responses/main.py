# Copyright (c) Microsoft. All rights reserved.
"""
Contoso Travel Policy & Expense Compliance Concierge (Multi-Agent Handoff Triage Edition)
Built with Microsoft Agent Framework (`HandoffBuilder`) and hosted on Microsoft Foundry (Responses Protocol v2.0.0).

Architecture:
- `triage_agent`: Front-desk intent router + `@agent_middleware` compliance guardrail
  ├── hands off to -> `domestic_specialist`: Domestic RMB travel allowance & tier-1/regular city specialist
  ├── hands off to -> `overseas_specialist`: International USD travel allowance & flight cabin specialist
  └── hands off to -> `audit_specialist`: Expense claim compliance auditing & approval matrix specialist
- Wrapped as a unified agent via `workflow.as_agent(name="travel-concierge-af")` and served by `ResponsesHostServer`.
"""

from __future__ import annotations

import json
import logging
import os
import time
import warnings
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from agent_framework import (
    Agent,
    AgentContext,
    AgentModeProvider,
    AgentResponse,
    AgentResponseUpdate,
    AgentSession,
    Content,
    ContextProvider,
    FileSystemAgentFileStore,
    FunctionInvocationContext,
    Message,
    ResponseStream,
    SessionContext,
    SupportsAgentRun,
    agent_middleware,
    create_harness_agent,
    function_middleware,
    tool,
)
from agent_framework._feature_stage import ExperimentalWarning
from agent_framework.foundry import FoundryChatClient
from agent_framework.orchestrations import HandoffBuilder, HandoffSentEvent
from agent_framework_foundry_hosting import ResponsesHostServer
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from pydantic import Field

warnings.filterwarnings("ignore", category=ExperimentalWarning)

# Load environment variables from .env file when running locally
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("travel_concierge_af")

POLICY_FILE = Path(__file__).with_name("travel-policy.txt")
HARNESS_BASE_DIR = Path(os.environ.get("HARNESS_WORKSPACE_DIR", "/tmp/travel_concierge_harness"))
HARNESS_MEMORY_DIR = HARNESS_BASE_DIR / "audit_memory"
HARNESS_WORKSPACE_DIR = HARNESS_BASE_DIR / "audit_workspace"

DOMESTIC_TIER_1_CITIES = {"北京", "上海", "深圳", "广州", "beijing", "shanghai", "shenzhen", "guangzhou"}
INTERNATIONAL_HIGH_COST_CITIES = {
    "new york",
    "san francisco",
    "tokyo",
    "london",
    "singapore",
    "seattle",
    "纽约",
    "旧金山",
    "东京",
    "伦敦",
    "新加坡",
    "西雅图",
}
SPECIALIST_AGENT_NAMES = {"domestic_specialist", "overseas_specialist", "audit_specialist"}


# ============================================================================
# 1. Function Tools (@tool) — Contoso Travel Policy & Expense Calculators
# ============================================================================
@tool(approval_mode="never_require")
def calculate_travel_allowance(
    city: Annotated[str, Field(description="出差目的地城市名称，例如 '上海'、'杭州'、'Seattle'、'Tokyo'")],
    days: Annotated[int, Field(description="出差总天数（正整数）", ge=1, le=90)],
    region_type: Annotated[
        str,
        Field(description="出差地区类型：'domestic'（中国境内，人民币 RMB）或 'international'（海外，美元 USD）"),
    ] = "domestic",
    has_director_special_approval: Annotated[
        bool,
        Field(description="是否已提前获得部门总监（Director）书面特批（境内餐饮补贴最高可上浮至 180 元/天）"),
    ] = False,
) -> str:
    """根据 Contoso 差旅报销管理规定，计算指定城市的每日住宿上限、餐饮补贴上限及出差周期总额度。"""
    normalized_city = city.strip().lower()
    is_domestic = region_type.strip().lower() != "international" and normalized_city not in INTERNATIONAL_HIGH_COST_CITIES

    if is_domestic:
        currency = "RMB"
        is_tier_1 = normalized_city in DOMESTIC_TIER_1_CITIES or any(
            c in city for c in ("北京", "上海", "深圳", "广州")
        )
        hotel_cap_per_night = 800 if is_tier_1 else 500
        meal_cap_per_day = 180 if has_director_special_approval else 120
        city_tier_label = "境内一线城市" if is_tier_1 else "境内常规城市"
    else:
        currency = "USD"
        is_high_cost = normalized_city in INTERNATIONAL_HIGH_COST_CITIES or any(
            c in normalized_city for c in ("new york", "san francisco", "tokyo", "london", "singapore", "seattle")
        )
        hotel_cap_per_night = 350 if is_high_cost else 250
        meal_cap_per_day = 100 if is_high_cost else 75
        city_tier_label = "海外高消费城市" if is_high_cost else "海外标准城市"

    nights = max(days - 1, 1)
    max_hotel_total = hotel_cap_per_night * nights
    max_meal_total = meal_cap_per_day * days
    max_combined_budget = max_hotel_total + max_meal_total

    return json.dumps(
        {
            "city": city,
            "city_tier": city_tier_label,
            "currency": currency,
            "days": days,
            "nights": nights,
            "hotel_cap_per_night": hotel_cap_per_night,
            "meal_cap_per_day": meal_cap_per_day,
            "has_director_special_approval": has_director_special_approval,
            "max_hotel_total": max_hotel_total,
            "max_meal_total": max_meal_total,
            "max_combined_budget": max_combined_budget,
            "receipt_threshold": "500 RMB" if currency == "RMB" else "75 USD",
            "submission_deadline_days": 30,
        },
        ensure_ascii=False,
    )


@tool(approval_mode="never_require")
def evaluate_reimbursement_claim(
    city: Annotated[str, Field(description="出差目的地城市名称")],
    days: Annotated[int, Field(description="出差天数", ge=1, le=90)],
    claimed_meal_per_day: Annotated[float, Field(description="员工申报的每日餐饮补贴金额")],
    claimed_hotel_per_night: Annotated[float, Field(description="员工申报的每晚酒店住宿金额")],
    days_since_trip_ended: Annotated[
        int,
        Field(description="距离出差结束已过去的自然日天数（规定须在 30 个自然日内提交）", ge=0),
    ] = 5,
    currency: Annotated[str, Field(description="币种：'RMB' 或 'USD'")] = "RMB",
    has_director_special_approval: Annotated[
        bool,
        Field(description="是否持有部门总监（Director）事前书面特批"),
    ] = False,
) -> str:
    """审核员工差旅报销申请单是否符合 Contoso 差旅政策，返回合规判定、超标明细及所需审批人级别。"""
    curr = currency.strip().upper()
    nights = max(days - 1, 1)
    total_claimed = round(claimed_meal_per_day * days + claimed_hotel_per_night * nights, 2)

    if curr == "RMB":
        is_tier_1 = any(c in city for c in ("北京", "上海", "深圳", "广州"))
        hotel_cap = 800.0 if is_tier_1 else 500.0
        meal_cap = 180.0 if has_director_special_approval else 120.0
        director_threshold = 5000.0
        vp_threshold = 20000.0
    else:
        normalized_city = city.strip().lower()
        is_high_cost = normalized_city in INTERNATIONAL_HIGH_COST_CITIES
        hotel_cap = 350.0 if is_high_cost else 250.0
        meal_cap = 100.0 if is_high_cost else 75.0
        director_threshold = 1000.0
        vp_threshold = 3000.0

    violations: list[str] = []
    if days_since_trip_ended > 30:
        violations.append(
            f"报销提交已逾期：出差结束已过 {days_since_trip_ended} 个自然日，超过第四条规定的 30 个自然日上限。"
        )
    if claimed_meal_per_day > meal_cap:
        if curr == "RMB" and claimed_meal_per_day <= 180.0 and not has_director_special_approval:
            violations.append(
                f"每日餐饮申报 {claimed_meal_per_day} RMB 超过常规标准 120 RMB/天，需补充部门总监（Director）事前书面特批（最高 180 RMB/天）。"
            )
        else:
            violations.append(
                f"每日餐饮申报 {claimed_meal_per_day} {curr} 超过政策上限 {meal_cap} {curr}/天。"
            )
    if claimed_hotel_per_night > hotel_cap:
        violations.append(
            f"每晚住宿申报 {claimed_hotel_per_night} {curr} 超过 {city} 政策上限 {hotel_cap} {curr}/晚。"
        )

    if total_claimed > vp_threshold:
        required_approver = "副总裁（VP）"
    elif total_claimed > director_threshold or has_director_special_approval or len(violations) > 0:
        required_approver = "部门总监（Department Director）"
    else:
        required_approver = "直属经理（Direct Manager）"

    status = "COMPLIANT" if not violations else "NON_COMPLIANT_OR_NEEDS_EXCEPTION"
    return json.dumps(
        {
            "audit_status": status,
            "city": city,
            "currency": curr,
            "total_claimed": total_claimed,
            "meal_cap_per_day": meal_cap,
            "hotel_cap_per_night": hotel_cap,
            "days_since_trip_ended": days_since_trip_ended,
            "required_approver": required_approver,
            "violations": violations,
        },
        ensure_ascii=False,
    )


# ============================================================================
# 2. Custom ContextProvider — Dynamically Grounds Agents in travel-policy.txt
# ============================================================================
class TravelPolicyContextProvider(ContextProvider):
    """Loads Contoso's travel-policy.txt and injects it into every SessionContext before model run."""

    def __init__(self, policy_path: Path = POLICY_FILE) -> None:
        super().__init__(source_id="contoso_travel_policy")
        self._policy_path = policy_path

    async def before_run(
        self,
        *,
        agent: Any,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if self._policy_path.exists():
            policy_text = self._policy_path.read_text(encoding="utf-8").strip()
            context.extend_instructions(
                self.source_id,
                f"以下是必须严格遵守的《Contoso 员工差旅报销管理规定》原文：\n\n{policy_text}",
            )


# ============================================================================
# 3. Middleware Pipeline — Compliance Guardrail & Tool Invocation Audit
# ============================================================================
FORBIDDEN_PATTERNS = ("拆分发票", "假发票", "虚开发票", "split invoice", "fake receipt")


@agent_middleware
async def compliance_guardrail_middleware(
    context: AgentContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    """Intercepts requests attempting invoice splitting or fraudulent reimbursement before calling the LLM."""
    user_messages = [
        msg.text.lower()
        for msg in context.messages
        if getattr(msg, "role", None) == "user" and getattr(msg, "text", None)
    ]
    latest_user_text = user_messages[-1] if user_messages else ""
    if any(pattern in latest_user_text for pattern in FORBIDDEN_PATTERNS):
        logger.warning("[Guardrail] Blocked prohibited invoice-splitting / fraud request.")
        blocked_text = (
            "【合规拦截】根据《Contoso 员工差旅报销管理规定》第四条第 4 款，严禁通过拆分发票或虚假凭证规避审批限额。"
            "如因特殊项目确需超标，请按规定在出差前向部门总监（Director）申请书面特批。"
        )
        if context.stream:
            async def _blocked_stream():
                yield AgentResponseUpdate(
                    role="assistant",
                    author_name=getattr(context.agent, "name", "triage_agent"),
                    contents=[Content.from_text(blocked_text)],
                )

            context.result = ResponseStream(_blocked_stream(), finalizer=AgentResponse.from_updates)
        else:
            context.result = AgentResponse(
                messages=[
                    Message(
                        "assistant",
                        [blocked_text],
                        author_name=getattr(context.agent, "name", "triage_agent"),
                    )
                ]
            )
        return
    await call_next()


@function_middleware
async def tool_audit_middleware(
    context: FunctionInvocationContext,
    call_next: Callable[[], Awaitable[None]],
) -> None:
    """Logs every function tool execution and its latency."""
    start = time.perf_counter()
    logger.info("[ToolAudit] Invoking tool=%s args=%s", context.function.name, context.arguments)
    await call_next()
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info("[ToolAudit] Completed tool=%s in %.1f ms", context.function.name, elapsed_ms)


# ============================================================================
# 4. Multi-Agent Handoff Triage Orchestration (HandoffBuilder)
# ============================================================================
def create_foundry_client() -> FoundryChatClient:
    """Creates the FoundryChatClient using keyless DefaultAzureCredential."""
    endpoint = (
        os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
        or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
        or ""
    )
    if not endpoint:
        raise RuntimeError(
            "Missing FOUNDRY_PROJECT_ENDPOINT or AZURE_AI_PROJECT_ENDPOINT environment variable."
        )
    model = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "gpt-5-mini")
    client = FoundryChatClient(
        project_endpoint=endpoint,
        model=model,
        credential=DefaultAzureCredential(),
    )
    client.function_invocation_configuration["max_iterations"] = 12
    client.function_invocation_configuration["include_detailed_errors"] = False
    return client


def _handoff_turn_termination(conversation: list[Message]) -> bool:
    """Terminates the current Handoff workflow turn once a specialist agent has answered or guardrail triggered."""
    if not conversation:
        return False
    last_msg = conversation[-1]
    if last_msg.role != "assistant":
        return False
    if last_msg.author_name in SPECIALIST_AGENT_NAMES:
        return True
    if "【合规拦截】" in (last_msg.text or ""):
        return True
    return False


def create_audit_harness_specialist(
    client: FoundryChatClient | None = None,
    policy_provider: TravelPolicyContextProvider | None = None,
) -> Agent:
    """Creates `audit_specialist` as a batteries-included HarnessAgent (`create_harness_agent`).

    Equipped with:
    - `TodoProvider`: Structured audit task decomposition (`todos_add`, `todos_complete`, etc.)
    - `AgentModeProvider(default_mode="execute")`: Autonomous execution mode + Plan/Execute switching
    - `FileMemoryProvider`: Session-isolated audit memory notes (`file_memory_write`, `file_memory_read`)
    - `FileAccessProvider`: Session-scoped sandboxed workspace file access (`file_access_*`)
    - `ContextWindowCompactionStrategy` + `CompactionProvider`: Automatic context compaction (128K window)
    - `TravelPolicyContextProvider` + `tool_audit_middleware`
    """
    chat_client = client or create_foundry_client()
    resolved_policy_provider = policy_provider or TravelPolicyContextProvider()

    return create_harness_agent(
        client=chat_client,
        name="audit_specialist",
        description="负责差旅报销单合规性审核、超标项核查、跨地区综合差旅测算、审计归档及三级审批矩阵判定的财务合规审计专家（HarnessAgent）。",
        harness_instructions=(
            "你是基于 Microsoft Agent Framework Harness 构建的高阶财务合规审计专家。\n"
            "收到报销单审核或综合差旅审计任务后，请在单轮内自主完成以下闭环（不要向用户反问或等待确认，工具调用期间不要输出过渡文本，待工具全部执行完毕后一次性输出完整报告）：\n"
            "1. 调用 `todos_add` 拆解本次审计的待办步骤（如：核算政策限额与违规项、归档审计备忘录）。\n"
            "2. 调用 `evaluate_reimbursement_claim`（及必要时调用 `calculate_travel_allowance`）执行确定性合规计算。\n"
            "3. 调用 `file_memory_write` 将本次审计结论摘要写入会话记忆文件 `audit_summary.md`（若用户明确要求生成工作区文件，可同时调用 `file_access_write`）。\n"
            "4. 调用 `todos_complete` 将已完成的审计待办项标记为完成，随后输出最终审计报告。"
        ),
        agent_instructions=(
            "你是 Contoso 【财务报销合规审计专家（audit_specialist · HarnessAgent）】。\n"
            "1. 在最终回答开头标明你的身份：`【财务合规审计专家 audit_specialist (HarnessAgent)】`。\n"
            "2. 严格引用《Contoso 员工差旅报销管理规定（2026 版）》第二条至第五条，清晰给出：\n"
            "   - **Harness 审计执行轨迹**：已完成的 Todo 步骤与已归档的记忆文件（`audit_summary.md`）；\n"
            "   - **合规结论**：`COMPLIANT` 或具体违规明细；\n"
            "   - **限额对比与时效核查**：各项申报金额 vs 制度上限、30 个自然日报销提交时效、500 RMB / 75 USD 发票要求；\n"
            "   - **审批流转级别**：Direct Manager / Department Director / VP。"
        ),
        tools=[calculate_travel_allowance, evaluate_reimbursement_claim],
        max_context_window_tokens=128_000,
        max_output_tokens=16_384,
        mode_provider=AgentModeProvider(default_mode="execute"),
        file_memory_store=FileSystemAgentFileStore(HARNESS_MEMORY_DIR),
        file_access_store=FileSystemAgentFileStore(HARNESS_WORKSPACE_DIR),
        file_access_session_scoped=True,
        file_access_disable_readonly_tool_approval=True,
        file_access_disable_write_tool_approval=True,
        disable_web_search=True,
        context_providers=[resolved_policy_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
    )


def create_handoff_participants(
    client: FoundryChatClient | None = None,
) -> tuple[Agent, Agent, Agent, Agent]:
    """Creates the Triage Agent and 3 Specialist Agents for Handoff orchestration."""
    chat_client = client or create_foundry_client()
    policy_provider = TravelPolicyContextProvider()

    triage_agent = Agent(
        client=chat_client,
        name="triage_agent",
        description="Contoso 差旅总台分诊路由专家，负责识别员工诉求并转交给对应的差旅或报销审计专科专家。",
        instructions=(
            "你是 Contoso 差旅总台分诊路由专家（triage_agent）。\n"
            "你本身不直接计算金额或审核报销单，而是根据用户问题立即调用对应的 handoff 转交工具（不要输出正文，直接调用转交工具）：\n"
            "1. 若问题涉及【报销单合规审核、具体申报金额是否超标、综合多笔差旅咨询、提交时效逾期判断或审批人判定】，"
            "必须立即调用 `handoff_to_audit_specialist` 转交给报销合规审计专家。\n"
            "2. 若问题仅涉及【海外/国际城市出差额度测算（如东京 Tokyo、西雅图 Seattle、纽约、伦敦、新加坡等美元 USD 标准）或国际机票舱位规定】，"
            "必须立即调用 `handoff_to_overseas_specialist` 转交给海外差旅专家。\n"
            "3. 若问题涉及【中国境内城市出差额度测算（如上海、北京、深圳、广州、杭州、成都等人民币 RMB 标准）或一般差旅政策咨询】，"
            "必须立即调用 `handoff_to_domestic_specialist` 转交给境内差旅专家。"
        ),
        middleware=[compliance_guardrail_middleware],
        default_options={"store": False},
        require_per_service_call_history_persistence=True,
    )

    domestic_specialist = Agent(
        client=chat_client,
        name="domestic_specialist",
        description="负责中国境内城市（人民币 RMB）住宿、餐饮补贴额度测算与政策解答的境内差旅专家。",
        instructions=(
            "你是 Contoso 【中国境内差旅政策专家（domestic_specialist）】。\n"
            "1. 在回答开头标明你的身份：`【境内差旅专家 domestic_specialist】`。\n"
            "2. 必须调用 `calculate_travel_allowance`（`region_type='domestic'`）测算准确的住宿上限、餐饮补贴上限与总预算。\n"
            "3. 严格引用《Contoso 员工差旅报销管理规定（2026 版）》第二条、第四条、第五条说明：适用币种（RMB）、每日餐饮上限（常规 120 元/天，Director 书面特批最高 180 元/天）、每晚住宿上限（一线城市 800 元/晚，其他城市 500 元/晚）、30 个自然日报销时效及审批人级别。"
        ),
        tools=[calculate_travel_allowance],
        context_providers=[policy_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
        require_per_service_call_history_persistence=True,
    )

    overseas_specialist = Agent(
        client=chat_client,
        name="overseas_specialist",
        description="负责海外及国际高消费城市（美元 USD）住宿、餐饮补贴测算与国际机票舱位规定的海外差旅专家。",
        instructions=(
            "你是 Contoso 【海外差旅与机票政策专家（overseas_specialist）】。\n"
            "1. 在回答开头标明你的身份：`【海外差旅专家 overseas_specialist】`。\n"
            "2. 必须调用 `calculate_travel_allowance`（`region_type='international'`）测算海外城市的美元（USD）住宿上限、每日餐饮补贴（Per Diem）及总预算。\n"
            "3. 严格引用《Contoso 员工差旅报销管理规定（2026 版）》第三条、第四条、第五条说明：国际高消费城市（350 USD/晚住宿、100 USD/天餐饮）与标准城市（250 USD/晚、75 USD/天）、国际机票舱位规定（6 小时航程分界）、75 USD 原始发票门槛、30 个自然日报销时效及审批人级别。"
        ),
        tools=[calculate_travel_allowance],
        context_providers=[policy_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
        require_per_service_call_history_persistence=True,
    )

    audit_specialist = create_audit_harness_specialist(
        client=chat_client,
        policy_provider=policy_provider,
    )

    return triage_agent, domestic_specialist, overseas_specialist, audit_specialist


def build_travel_handoff_workflow(client: FoundryChatClient | None = None):
    """Builds the multi-agent Handoff workflow with Triage routing to 3 domain specialists."""
    triage_agent, domestic_specialist, overseas_specialist, audit_specialist = (
        create_handoff_participants(client)
    )
    return (
        HandoffBuilder(
            name="contoso_travel_handoff_workflow",
            participants=[
                triage_agent,
                domestic_specialist,
                overseas_specialist,
                audit_specialist,
            ],
            description="Contoso 差旅分诊路由多智能体工作流（Triage -> 境内专家 / 海外专家 / 财务审计专家）",
            termination_condition=_handoff_turn_termination,
        )
        .with_start_agent(triage_agent)
        .add_handoff(
            triage_agent,
            [domestic_specialist, overseas_specialist, audit_specialist],
        )
        .add_handoff(domestic_specialist, [audit_specialist, overseas_specialist])
        .add_handoff(overseas_specialist, [audit_specialist, domestic_specialist])
        .add_handoff(audit_specialist, [domestic_specialist, overseas_specialist])
        .enable_return_to_previous(False)
        .build()
    )


class HandoffTriageAgent:
    """Stateless per-turn adapter around HandoffBuilder workflow for ResponsesHostServer & multi-turn sessions."""

    def __init__(
        self,
        client: FoundryChatClient | None = None,
        *,
        name: str = "travel-concierge-af",
        description: str = "Contoso 差旅分诊路由多智能体助手（Triage + 境内差旅专家 + 海外差旅专家 + 财务合规审计专家）",
    ) -> None:
        self._client = client or create_foundry_client()
        self.id = name
        self.name = name
        self.description = description
        self.context_providers: list[ContextProvider] = []

    def create_session(self, *, session_id: str | None = None) -> AgentSession:
        return AgentSession(session_id=session_id)

    def get_session(self, service_session_id: str, *, session_id: str | None = None) -> AgentSession:
        return AgentSession(service_session_id=service_session_id, session_id=session_id)

    def run(
        self,
        messages: Any = None,
        *,
        stream: bool = False,
        session: AgentSession | None = None,
        **kwargs: Any,
    ) -> ResponseStream[AgentResponseUpdate, AgentResponse] | Awaitable[AgentResponse]:
        workflow = build_travel_handoff_workflow(self._client)
        workflow_agent = workflow.as_agent(name=self.name, description=self.description)
        # ResponsesHostServer passes runtime `options` in kwargs; WorkflowAgent does not use `options`.
        kwargs.pop("options", None)
        return workflow_agent.run(messages, stream=stream, session=session, **kwargs)


def create_travel_concierge_agent() -> Agent:
    """Creates a single-agent instance with all tools, ContextProvider, and middleware (for direct structured output / session tests)."""
    client = create_foundry_client()
    return Agent(
        client=client,
        name="travel-concierge-direct",
        description="Contoso Travel Policy & Expense Compliance Concierge (Direct Single-Agent).",
        instructions=(
            "你是 Contoso 企业差旅政策与报销合规智能助手。\n"
            "严格依据《Contoso 员工差旅报销管理规定（2026 版）》回答问题，并优先调用 `calculate_travel_allowance` 或 `evaluate_reimbursement_claim` 工具。"
        ),
        tools=[calculate_travel_allowance, evaluate_reimbursement_claim],
        context_providers=[TravelPolicyContextProvider()],
        middleware=[compliance_guardrail_middleware, tool_audit_middleware],
        default_options={"store": False},
    )


def create_hosted_handoff_agent() -> SupportsAgentRun:
    """Creates the hosted Multi-Agent Handoff Triage entrypoint for ResponsesHostServer."""
    return HandoffTriageAgent()


def main() -> None:
    handoff_agent = create_hosted_handoff_agent()
    server = ResponsesHostServer(handoff_agent)
    server.run()


if __name__ == "__main__":
    main()


