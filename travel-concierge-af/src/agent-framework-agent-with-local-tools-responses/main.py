# Copyright (c) Microsoft. All rights reserved.
"""
Contoso Travel Policy & Expense Compliance Concierge
Built with Microsoft Agent Framework and hosted on Microsoft Foundry (Responses Protocol v2.0.0).

Core manual capabilities implemented in this agent:
1. FoundryChatClient + DefaultAzureCredential (Keyless RBAC authentication)
2. Function Tools (@tool) with Pydantic Field schemas and automatic invocation
3. Custom ContextProvider (TravelPolicyContextProvider) injecting travel-policy.txt before each run
4. Middleware Pipeline (@agent_middleware compliance guardrail + @function_middleware audit logger)
5. ResponsesHostServer for one-command Foundry Hosted Agent deployment via `azd deploy`
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Annotated, Any

from agent_framework import (
    Agent,
    AgentContext,
    AgentResponse,
    AgentSession,
    ContextProvider,
    FunctionInvocationContext,
    Message,
    SessionContext,
    agent_middleware,
    function_middleware,
    tool,
)
from agent_framework.foundry import FoundryChatClient
from agent_framework_foundry_hosting import ResponsesHostServer
from azure.identity import DefaultAzureCredential
from dotenv import load_dotenv
from pydantic import Field

# Load environment variables from .env file when running locally
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("travel_concierge_af")

POLICY_FILE = Path(__file__).with_name("travel-policy.txt")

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
# 2. Custom ContextProvider — Dynamically Grounds Agent in travel-policy.txt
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
    latest_text = " ".join(
        msg.text.lower() for msg in context.messages if getattr(msg, "text", None)
    )
    if any(pattern in latest_text for pattern in FORBIDDEN_PATTERNS):
        logger.warning("[Guardrail] Blocked prohibited invoice-splitting / fraud request.")
        context.result = AgentResponse(
            messages=[
                Message(
                    "assistant",
                    [
                        "【合规拦截】根据《Contoso 员工差旅报销管理规定》第四条第 4 款，严禁通过拆分发票或虚假凭证规避审批限额。"
                        "如因特殊项目确需超标，请按规定在出差前向部门总监（Director）申请书面特批。"
                    ],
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
# 4. Agent Factory & Foundry Hosted Agent Server Entrypoint
# ============================================================================
AGENT_INSTRUCTIONS = (
    "你是 Contoso 企业差旅政策与报销合规智能助手（Contoso Travel Policy & Expense Concierge），"
    "基于 Microsoft Agent Framework 构建并托管在 Microsoft Foundry 上。\n"
    "回答规则：\n"
    "1. 严格依据注入的《Contoso 员工差旅报销管理规定（2026 版）》回答问题，引用具体条款（如第二条、第三条、第四条、第五条）。\n"
    "2. 涉及城市额度测算或报销单合规审核时，必须优先调用 `calculate_travel_allowance` 或 `evaluate_reimbursement_claim` 工具获取精确结果，切勿心算猜测。\n"
    "3. 清晰列出：适用币种、每日餐饮补贴上限、每晚住宿上限、报销提交时效（30 个自然日）以及所需审批人级别。"
)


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
    client.function_invocation_configuration["max_iterations"] = 6
    client.function_invocation_configuration["include_detailed_errors"] = False
    return client


def create_travel_concierge_agent() -> Agent:
    """Constructs the Microsoft Agent Framework Agent with tools, ContextProvider, and middleware."""
    client = create_foundry_client()
    return Agent(
        client=client,
        name="travel-concierge-af",
        description="Contoso Travel Policy & Expense Compliance Concierge built with Microsoft Agent Framework.",
        instructions=AGENT_INSTRUCTIONS,
        tools=[calculate_travel_allowance, evaluate_reimbursement_claim],
        context_providers=[TravelPolicyContextProvider()],
        middleware=[compliance_guardrail_middleware, tool_audit_middleware],
        # History will be managed by the hosting infrastructure, thus there
        # is no need to store history by the service.
        default_options={"store": False},
    )


def main() -> None:
    agent = create_travel_concierge_agent()
    server = ResponsesHostServer(agent)
    server.run()


if __name__ == "__main__":
    main()

