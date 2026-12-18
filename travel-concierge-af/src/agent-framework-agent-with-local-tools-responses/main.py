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
import re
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
from agent_framework.foundry import FoundryChatClient, FoundryMemoryProvider
from agent_framework.observability import (
    configure_otel_providers,
    enable_instrumentation,
    get_tracer,
)
from agent_framework.orchestrations import HandoffBuilder, HandoffSentEvent
from agent_framework_azure_ai_search import AzureAISearchContextProvider
from agent_framework_foundry_hosting import ResponsesHostServer
from azure.identity import DefaultAzureCredential
from azure.identity.aio import DefaultAzureCredential as AsyncDefaultAzureCredential
from dotenv import load_dotenv
from opentelemetry import trace as otel_trace
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult
from pydantic import Field

warnings.filterwarnings("ignore", category=ExperimentalWarning)

# Load environment variables from .env file when running locally
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logging.getLogger("azure").setLevel(logging.WARNING)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("travel_concierge_af")

POLICY_FILE = Path(__file__).with_name("travel-policy.txt")
SAMPLE_RECEIPT_IMAGE_PATH = Path(__file__).parent / "sample_receipts" / "shenzhen_trip_receipt.png"
DEFAULT_KNOWLEDGE_BASE_NAME = os.environ.get(
    "AZURE_SEARCH_KNOWLEDGE_BASE_NAME",
    "contoso-travel-policy-kb",
)
DEFAULT_SEARCH_INDEX_NAME = os.environ.get(
    "AZURE_SEARCH_INDEX_NAME",
    "contoso-travel-policy-idx",
)
DEFAULT_PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
)
DEFAULT_MEMORY_STORE_NAME = os.environ.get(
    "FOUNDRY_MEMORY_STORE_NAME",
    "contoso-travel-memory-store",
)
DEFAULT_MEMORY_SCOPE = os.environ.get(
    "FOUNDRY_MEMORY_SCOPE",
    "employee_zhangwei",
)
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
# 0. OpenTelemetry + Azure Application Insights Full-Stack Observability
# ============================================================================
class ContosoSpanRecorder(SpanExporter):
    """In-memory ring buffer SpanExporter for inspecting Agent Framework & Foundry telemetry spans."""

    def __init__(self, max_spans: int = 500) -> None:
        self.max_spans = max_spans
        self.spans: list[dict[str, Any]] = []

    def export(self, spans: tuple[ReadableSpan, ...] | list[ReadableSpan]) -> SpanExportResult:
        for span in spans:
            ctx = span.get_span_context()
            duration_ms = 0.0
            if span.start_time and span.end_time:
                duration_ms = round((span.end_time - span.start_time) / 1_000_000, 2)
            self.spans.append(
                {
                    "name": span.name,
                    "trace_id": f"{ctx.trace_id:032x}" if ctx else "",
                    "span_id": f"{ctx.span_id:016x}" if ctx else "",
                    "duration_ms": duration_ms,
                    "attributes": dict(span.attributes or {}),
                }
            )
        if len(self.spans) > self.max_spans:
            self.spans = self.spans[-self.max_spans :]
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:
        return None


_SPAN_RECORDER = ContosoSpanRecorder()
_OBSERVABILITY_STATUS: dict[str, Any] = {
    "configured": False,
    "app_insights_enabled": False,
    "app_insights_source": "none",
    "service_name": "travel-concierge-af",
}


def configure_foundry_observability(
    *,
    service_name: str = "travel-concierge-af",
    service_version: str = "5.0.0",
    enable_sensitive_data: bool = True,
) -> dict[str, Any]:
    """Configures Agent Framework OpenTelemetry instrumentation + Azure Monitor Application Insights.

    Dynamically resolves the Application Insights connection string from either:
    1. `APPLICATIONINSIGHTS_CONNECTION_STRING` environment variable, or
    2. `AIProjectClient.telemetry.get_application_insights_connection_string()` via keyless `DefaultAzureCredential`.
    """
    global _OBSERVABILITY_STATUS
    if _OBSERVABILITY_STATUS["configured"]:
        return _OBSERVABILITY_STATUS

    conn_str = os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING", "").strip()
    conn_source = "env:APPLICATIONINSIGHTS_CONNECTION_STRING" if conn_str else "none"

    if not conn_str and DEFAULT_PROJECT_ENDPOINT and os.environ.get(
        "FOUNDRY_OTEL_ENABLED", "true"
    ).strip().lower() not in {"0", "false", "no"}:
        try:
            from azure.ai.projects import AIProjectClient

            project_client = AIProjectClient(
                endpoint=DEFAULT_PROJECT_ENDPOINT,
                credential=DefaultAzureCredential(),
            )
            resolved = project_client.telemetry.get_application_insights_connection_string()
            if resolved:
                conn_str = resolved.strip()
                conn_source = "foundry_project_telemetry_connection"
        except Exception as exc:
            logger.debug("[Observability] Application Insights auto-discovery skipped: %s", exc)

    app_insights_ok = False
    exporters: list[Any] = [_SPAN_RECORDER]
    if conn_str:
        try:
            from azure.monitor.opentelemetry.exporter import AzureMonitorTraceExporter

            exporters.insert(0, AzureMonitorTraceExporter.from_connection_string(conn_str))
            app_insights_ok = True
            logger.info(
                "[Observability] Azure Monitor Application Insights TraceExporter enabled (source=%s)",
                conn_source,
            )
        except Exception as exc:
            logger.warning("[Observability] AzureMonitorTraceExporter setup failed: %s", exc)

    try:
        configure_otel_providers(
            service_name=service_name,
            service_version=service_version,
            enable_sensitive_data=enable_sensitive_data,
            enable_message_events=True,
            exporters=exporters,
        )
    except Exception as exc:
        logger.warning("[Observability] OpenTelemetry provider setup warning: %s", exc)

    _OBSERVABILITY_STATUS = {
        "configured": True,
        "app_insights_enabled": app_insights_ok,
        "app_insights_source": conn_source if app_insights_ok else "in_memory_otel_only",
        "service_name": service_name,
        "service_version": service_version,
    }
    return _OBSERVABILITY_STATUS


def get_recorded_spans() -> list[dict[str, Any]]:
    """Returns all OpenTelemetry spans captured by ContosoSpanRecorder in this process."""
    return list(_SPAN_RECORDER.spans)


def build_multimodal_receipt_message(
    prompt: str = (
        "请识别这张增值税电子普通发票（差旅结算水单）图片中的出差员工、工号、目的地城市、出差天数、"
        "住宿与餐饮单价及总额、提交时效与特批单号，并结合 Foundry IQ 差旅制度与 Foundry Memory 员工档案执行完整合规审计。"
    ),
    *,
    image_path: Path | str | None = None,
    image_bytes: bytes | None = None,
    media_type: str = "image/png",
) -> Message:
    """Builds a multimodal user `Message` combining text instructions with an invoice/receipt image (`Content.from_data`)."""
    if image_bytes is None:
        resolved_path = Path(image_path) if image_path else SAMPLE_RECEIPT_IMAGE_PATH
        image_bytes = resolved_path.read_bytes()
    return Message(
        "user",
        [
            Content.from_text(prompt),
            Content.from_data(data=image_bytes, media_type=media_type),
        ],
    )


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
# 2. Foundry IQ ContextProvider — Agentic Retrieval via Azure AI Search KB
# ============================================================================
class TravelPolicyContextProvider(ContextProvider):
    """Offline fallback ContextProvider that loads Contoso's local travel-policy.txt."""

    def __init__(self, policy_path: Path = POLICY_FILE) -> None:
        super().__init__(source_id="contoso_travel_policy_local")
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
                f"以下是必须严格遵守的《Contoso 员工差旅报销管理规定》原文（本地离线回退源）：\n\n{policy_text}",
            )


class FoundryIQPolicyContextProvider(AzureAISearchContextProvider):
    """Foundry IQ (`AzureAISearchContextProvider` in `mode='agentic'`) grounded on `contoso-travel-policy-kb`.

    Performs multi-hop sub-query planning, hybrid vector + BM25 search, and L2 semantic reranking
    via Azure AI Search Knowledge Base, attaches structured source citations, and gracefully falls back
    to local `travel-policy.txt` if Azure AI Search is offline.
    """

    def __init__(
        self,
        *,
        endpoint: str | None = None,
        knowledge_base_name: str | None = None,
        credential: Any | None = None,
        fallback_policy_path: Path = POLICY_FILE,
    ) -> None:
        resolved_endpoint = endpoint or os.environ.get("AZURE_SEARCH_ENDPOINT")
        if not resolved_endpoint:
            raise RuntimeError("Missing AZURE_SEARCH_ENDPOINT environment variable.")
        resolved_kb = knowledge_base_name or os.environ.get(
            "AZURE_SEARCH_KNOWLEDGE_BASE_NAME",
            DEFAULT_KNOWLEDGE_BASE_NAME,
        )
        self._owns_credential = credential is None
        resolved_credential = credential or AsyncDefaultAzureCredential()
        super().__init__(
            source_id="foundry_iq_travel_policy",
            endpoint=resolved_endpoint,
            knowledge_base_name=resolved_kb,
            credential=resolved_credential,
            mode="agentic",
            knowledge_base_output_mode="extractive_data",
            retrieval_reasoning_effort="low",
        )
        self._fallback_provider = TravelPolicyContextProvider(policy_path=fallback_policy_path)
        self.last_retrieved_citations: list[dict[str, Any]] = []
        self._retrieval_cache: dict[str, tuple[str, list[dict[str, Any]]]] = {}

    async def close(self) -> None:
        await super().close()
        if self._owns_credential and hasattr(self.credential, "close"):
            await self.credential.close()

    async def before_run(
        self,
        *,
        agent: SupportsAgentRun,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if os.environ.get("FOUNDRY_IQ_ENABLED", "true").strip().lower() in {"0", "false", "no"}:
            await self._fallback_provider.before_run(
                agent=agent, session=session, context=context, state=state
            )
            return

        user_messages = [
            msg
            for msg in context.input_messages
            if msg and msg.role == "user" and msg.text and msg.text.strip()
        ]
        if not user_messages:
            return

        recent_user_messages = user_messages[-3:]
        text_only_messages = [
            Message("user", [m.text.strip()])
            for m in recent_user_messages
            if m.text and m.text.strip()
        ]
        cache_key = " || ".join(m.text.strip() for m in text_only_messages if m.text)
        tracer = get_tracer()

        if cache_key in self._retrieval_cache:
            formatted_instruction, cached_citations = self._retrieval_cache[cache_key]
            self.last_retrieved_citations = cached_citations
            context.extend_instructions(self.source_id, formatted_instruction)
            with tracer.start_as_current_span("foundry_iq.agentic_retrieve") as span:
                span.set_attribute("foundry_iq.kb_name", self.knowledge_base_name or "")
                span.set_attribute("foundry_iq.cache_hit", True)
                span.set_attribute("foundry_iq.citations_count", len(cached_citations))
                span.set_attribute(
                    "foundry_iq.citation_ids",
                    ",".join(c.get("id", "") for c in cached_citations),
                )
            logger.info(
                "[Foundry IQ] Cache hit for KB '%s' (%d citations)",
                self.knowledge_base_name,
                len(cached_citations),
            )
            return

        try:
            with tracer.start_as_current_span("foundry_iq.agentic_retrieve") as span:
                span.set_attribute("foundry_iq.kb_name", self.knowledge_base_name or "")
                span.set_attribute("foundry_iq.cache_hit", False)
                kb_messages = await self._agentic_search(text_only_messages)
                citations: list[dict[str, Any]] = []
                seen_ids: set[str] = set()
                extracted_chunks: list[str] = []

                for msg in kb_messages:
                    for content_item in msg.contents or []:
                        for ann in getattr(content_item, "annotations", None) or []:
                            extra = ann.get("additional_properties") or {}
                            src = extra.get("source_data") or {}
                            doc_id = src.get("id") or extra.get("doc_key") or ann.get("title") or "unknown"
                            if doc_id in seen_ids:
                                continue
                            seen_ids.add(doc_id)
                            clause_num = src.get("clause_number", "")
                            category = src.get("category", "")
                            doc_title = src.get("doc_title", "Contoso 员工差旅报销管理规定（2026 版）")
                            page_chunk = src.get("page_chunk", "")
                            score = extra.get("reranker_score")
                            citations.append(
                                {
                                    "id": doc_id,
                                    "doc_title": doc_title,
                                    "clause_number": clause_num,
                                    "category": category,
                                    "reranker_score": round(float(score), 4) if score is not None else None,
                                    "page_chunk": page_chunk,
                                }
                            )
                            if page_chunk:
                                extracted_chunks.append(
                                    f"- [{doc_id} | {clause_num} · {category}] {page_chunk}"
                                )

                    if not extracted_chunks and msg.text:
                        extracted_chunks.append(msg.text)

                if not extracted_chunks:
                    raise RuntimeError("Foundry IQ Knowledge Base returned empty chunks.")

                self.last_retrieved_citations = citations
                span.set_attribute("foundry_iq.citations_count", len(citations))
                span.set_attribute(
                    "foundry_iq.citation_ids",
                    ",".join(c.get("id", "") for c in citations),
                )
                citation_summary = ", ".join(
                    f"{c['id']}({c['clause_number']})" for c in citations if c.get("id")
                )
                logger.info(
                    "[Foundry IQ] Agentic Retrieval from KB '%s' -> %d citations: [%s]",
                    self.knowledge_base_name,
                    len(citations),
                    citation_summary,
                )

                formatted_instruction = (
                    f"以下是通过 **Microsoft Foundry IQ**（Azure AI Search 知识库 `{self.knowledge_base_name}`，"
                    f"`mode='agentic'` 多跳子查询规划 + 混合向量检索 + L2 语义重排）实时检索到的《Contoso 员工差旅报销管理规定（2026 版）》权威条款及溯源引用 ID：\n\n"
                    + "\n\n".join(extracted_chunks)
                    + f"\n\n请在回答或审计报告中明确引用上述条款编号及对应的 Foundry IQ 知识库溯源 ID（如 `{citations[0]['id'] if citations else 'contoso-policy-2026-art-02'}`）。"
                )
                self._retrieval_cache[cache_key] = (formatted_instruction, citations)
                context.extend_instructions(self.source_id, formatted_instruction)
        except Exception as exc:
            logger.warning(
                "[Foundry IQ] Agentic retrieval failed (%s); falling back to local travel-policy.txt.",
                exc,
            )
            await self._fallback_provider.before_run(
                agent=agent, session=session, context=context, state=state
            )


_SHARED_POLICY_PROVIDER: FoundryIQPolicyContextProvider | None = None


def create_policy_context_provider() -> FoundryIQPolicyContextProvider:
    """Returns a shared FoundryIQPolicyContextProvider singleton to reuse KB metadata & connection pool."""
    global _SHARED_POLICY_PROVIDER
    if _SHARED_POLICY_PROVIDER is None:
        _SHARED_POLICY_PROVIDER = FoundryIQPolicyContextProvider()
    return _SHARED_POLICY_PROVIDER


# ============================================================================
# 2B. Foundry Memory ContextProvider — Persistent Long-Term Memory Store
# ============================================================================
def sanitize_memory_scope(raw_scope: str) -> str:
    """Normalizes a scope string to satisfy Foundry Memory Store's `[A-Za-z0-9_-]` constraint."""
    cleaned = re.sub(r"[^A-Za-z0-9_-]", "_", (raw_scope or "default_employee").strip())
    return cleaned[:256] or "default_employee"


class ContosoFoundryMemoryProvider(FoundryMemoryProvider):
    """Foundry Memory (`FoundryMemoryProvider`) backed by `contoso-travel-memory-store`.

    Provides cross-session long-term memory (`user_profile` + `chat_summary`) via Microsoft Foundry
    Memory Store:
    1. Retrieves static employee profile memories (Employee ID, department, manager/director/VP hierarchy,
       pre-approved special exception waivers such as `#EXC-2026-089`, and hotel preferences) and
       contextual memories via `project_client.beta.memory_stores.search_memories`.
    2. Injects retrieved memories via `context.extend_instructions(...)` so multi-agent `HandoffBuilder`
       history and `response_format` structured outputs remain clean.
    3. Supports automatic background memory updates (`after_run`) as well as explicit synchronous
       memory extraction (`remember_messages`) for real-time cross-session recall.
    """

    def __init__(
        self,
        *,
        project_endpoint: str | None = None,
        memory_store_name: str | None = None,
        scope: str | None = None,
        credential: Any | None = None,
        update_delay: int = 300,
        auto_update: bool = False,
    ) -> None:
        resolved_endpoint = (
            project_endpoint
            or os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
            or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
            or DEFAULT_PROJECT_ENDPOINT
        )
        if not resolved_endpoint:
            raise RuntimeError(
                "Missing FOUNDRY_PROJECT_ENDPOINT or AZURE_AI_PROJECT_ENDPOINT environment variable."
            )
        resolved_store = memory_store_name or os.environ.get(
            "FOUNDRY_MEMORY_STORE_NAME",
            DEFAULT_MEMORY_STORE_NAME,
        )
        raw_scope = scope or os.environ.get("FOUNDRY_MEMORY_SCOPE", DEFAULT_MEMORY_SCOPE)
        normalized_scope = sanitize_memory_scope(raw_scope)
        self._owns_credential = credential is None
        self._credential = credential or AsyncDefaultAzureCredential()
        super().__init__(
            source_id="foundry_memory_employee_profile",
            project_endpoint=resolved_endpoint,
            credential=self._credential,
            allow_preview=True,
            memory_store_name=resolved_store,
            scope=normalized_scope,
            update_delay=update_delay,
        )
        self.auto_update = auto_update or (
            os.environ.get("FOUNDRY_MEMORY_AUTO_UPDATE", "false").strip().lower() in {"1", "true", "yes"}
        )
        self.last_retrieved_memories: list[dict[str, Any]] = []
        self.last_update_operations: list[dict[str, Any]] = []
        self._memory_cache: dict[tuple[str, str], tuple[str, list[dict[str, Any]]]] = {}
        self._static_cache: dict[str, list[dict[str, Any]]] = {}

    def set_scope(self, new_scope: str) -> str:
        """Switches the active employee memory scope (sanitized to `[A-Za-z0-9_-]`)."""
        self.scope = sanitize_memory_scope(new_scope)
        return self.scope

    async def close(self) -> None:
        if self.project_client and hasattr(self.project_client, "close"):
            await self.project_client.close()
        if self._owns_credential and hasattr(self._credential, "close"):
            await self._credential.close()

    async def remember_messages(
        self,
        messages: list[dict[str, str]],
        *,
        scope: str | None = None,
        wait: bool = True,
    ) -> list[dict[str, Any]]:
        """Explicitly extracts and stores conversation messages into Foundry Memory Store."""
        target_scope = sanitize_memory_scope(scope or self.scope or DEFAULT_MEMORY_SCOPE)
        items = [
            {
                "type": "message",
                "role": msg.get("role", "user"),
                "content": msg.get("content", ""),
            }
            for msg in messages
            if msg.get("content", "").strip()
        ]
        if not items:
            return []

        poller = await self.project_client.beta.memory_stores.begin_update_memories(
            name=self.memory_store_name,
            scope=target_scope,
            items=items,
            update_delay=0 if wait else self.update_delay,
        )
        ops: list[dict[str, Any]] = []
        if wait:
            result = await poller.result()
            for op in getattr(result, "memory_operations", None) or []:
                item = getattr(op, "memory_item", None)
                ops.append(
                    {
                        "operation": getattr(op, "kind", "updated"),
                        "memory_id": getattr(item, "memory_id", ""),
                        "kind": getattr(item, "kind", ""),
                        "scope": getattr(item, "scope", target_scope),
                        "content": getattr(item, "content", ""),
                    }
                )
            self.last_update_operations = ops
            # Invalidate caches for target_scope so new memories are immediately visible
            self._static_cache.pop(target_scope, None)
            keys_to_remove = [k for k in self._memory_cache if k[0] == target_scope]
            for k in keys_to_remove:
                self._memory_cache.pop(k, None)
            logger.info(
                "[Foundry Memory] Updated store '%s' (scope='%s') -> %d memory operations",
                self.memory_store_name,
                target_scope,
                len(ops),
            )
        return ops

    async def before_run(
        self,
        *,
        agent: SupportsAgentRun,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if os.environ.get("FOUNDRY_MEMORY_ENABLED", "true").strip().lower() in {"0", "false", "no"}:
            return

        active_scope = sanitize_memory_scope(self.scope or context.session_id or DEFAULT_MEMORY_SCOPE)
        user_messages = [
            msg
            for msg in context.input_messages
            if msg and msg.role == "user" and msg.text and msg.text.strip()
        ]
        if not user_messages:
            return

        recent_user_messages = user_messages[-3:]
        query_key = " || ".join(m.text.strip() for m in recent_user_messages if m.text)
        cache_key = (active_scope, query_key)
        tracer = get_tracer()

        if cache_key in self._memory_cache:
            formatted_instruction, cached_memories = self._memory_cache[cache_key]
            self.last_retrieved_memories = cached_memories
            with tracer.start_as_current_span("foundry_memory.recall") as span:
                span.set_attribute("foundry_memory.store_name", self.memory_store_name)
                span.set_attribute("foundry_memory.scope", active_scope)
                span.set_attribute("foundry_memory.cache_hit", True)
                span.set_attribute("foundry_memory.recalled_count", len(cached_memories))
            if formatted_instruction:
                context.extend_instructions(self.source_id, formatted_instruction)
            return

        try:
            with tracer.start_as_current_span("foundry_memory.recall") as span:
                span.set_attribute("foundry_memory.store_name", self.memory_store_name)
                span.set_attribute("foundry_memory.scope", active_scope)
                span.set_attribute("foundry_memory.cache_hit", False)
                if active_scope not in self._static_cache:
                    static_result = await self.project_client.beta.memory_stores.search_memories(
                        name=self.memory_store_name,
                        scope=active_scope,
                    )
                    self._static_cache[active_scope] = [
                        {
                            "memory_id": m.memory_item.memory_id,
                            "kind": m.memory_item.kind,
                            "scope": m.memory_item.scope,
                            "content": m.memory_item.content,
                        }
                        for m in (static_result.memories or [])
                        if getattr(m, "memory_item", None) and m.memory_item.content
                    ]

                items = [
                    {"type": "message", "role": "user", "content": m.text}
                    for m in recent_user_messages
                    if m.text and m.text.strip()
                ]
                contextual_result = await self.project_client.beta.memory_stores.search_memories(
                    name=self.memory_store_name,
                    scope=active_scope,
                    items=items,
                )
                contextual_memories = [
                    {
                        "memory_id": m.memory_item.memory_id,
                        "kind": m.memory_item.kind,
                        "scope": m.memory_item.scope,
                        "content": m.memory_item.content,
                    }
                    for m in (contextual_result.memories or [])
                    if getattr(m, "memory_item", None) and m.memory_item.content
                ]

                combined: list[dict[str, Any]] = []
                seen_contents: set[str] = set()
                for mem in self._static_cache.get(active_scope, []) + contextual_memories:
                    content_str = str(mem.get("content", "")).strip()
                    if content_str and content_str not in seen_contents:
                        seen_contents.add(content_str)
                        combined.append(mem)

                self.last_retrieved_memories = combined
                span.set_attribute("foundry_memory.recalled_count", len(combined))
                if not combined:
                    self._memory_cache[cache_key] = ("", [])
                    return

                memory_lines = [
                    f"- [{m['kind']} | id={m['memory_id'][:16]}...] {m['content']}"
                    for m in combined
                ]
                logger.info(
                    "[Foundry Memory] Retrieved %d memories from store '%s' (scope='%s')",
                    len(combined),
                    self.memory_store_name,
                    active_scope,
                )
                formatted_instruction = (
                    f"以下是通过 **Microsoft Foundry Memory**（长期记忆库 `{self.memory_store_name}`，`scope='{active_scope}'`）"
                    f"检索到的当前员工长期差旅档案、组织汇报关系、已获批特批单及个人差旅偏好：\n\n"
                    + "\n".join(memory_lines)
                    + "\n\n当员工提问涉及“我/本人”的职级汇报线、所属部门、常驻城市、已持有的总监书面特批单（如 `#EXC-2026-089`）或个人住宿偏好时，"
                    "请自动结合上述 Foundry Memory 长期记忆进行个性化测算与合规审计（例如自动识别其是否持有有效总监特批、指明对应的具体审批人姓名）。"
                )
                self._memory_cache[cache_key] = (formatted_instruction, combined)
                context.extend_instructions(self.source_id, formatted_instruction)
        except Exception as exc:
            logger.warning(
                "[Foundry Memory] Memory search failed for store '%s' (scope='%s'): %s",
                self.memory_store_name,
                active_scope,
                exc,
            )

    async def after_run(
        self,
        *,
        agent: SupportsAgentRun,
        session: AgentSession,
        context: SessionContext,
        state: dict[str, Any],
    ) -> None:
        if not self.auto_update:
            return
        if os.environ.get("FOUNDRY_MEMORY_ENABLED", "true").strip().lower() in {"0", "false", "no"}:
            return
        try:
            await super().after_run(agent=agent, session=session, context=context, state=state)
        except Exception as exc:
            logger.warning("[Foundry Memory] Non-critical after_run update warning: %s", exc)


_SHARED_MEMORY_PROVIDER: ContosoFoundryMemoryProvider | None = None


def create_memory_context_provider() -> ContosoFoundryMemoryProvider:
    """Returns a shared ContosoFoundryMemoryProvider singleton."""
    global _SHARED_MEMORY_PROVIDER
    if _SHARED_MEMORY_PROVIDER is None:
        _SHARED_MEMORY_PROVIDER = ContosoFoundryMemoryProvider()
    return _SHARED_MEMORY_PROVIDER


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
        with get_tracer().start_as_current_span("middleware.compliance_guardrail") as span:
            span.set_attribute("guardrail.blocked", True)
            span.set_attribute("guardrail.agent", getattr(context.agent, "name", "triage_agent"))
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
    """Logs every function tool execution and its latency, and emits a custom OpenTelemetry span."""
    start = time.perf_counter()
    logger.info("[ToolAudit] Invoking tool=%s args=%s", context.function.name, context.arguments)
    with get_tracer().start_as_current_span("middleware.tool_audit") as span:
        span.set_attribute("tool.name", context.function.name)
        await call_next()
        elapsed_ms = (time.perf_counter() - start) * 1000
        span.set_attribute("tool.duration_ms", round(elapsed_ms, 2))
    logger.info("[ToolAudit] Completed tool=%s in %.1f ms", context.function.name, elapsed_ms)


# ============================================================================
# 4. Multi-Agent Handoff Triage Orchestration (HandoffBuilder)
# ============================================================================
def create_foundry_client() -> FoundryChatClient:
    """Creates the FoundryChatClient using keyless DefaultAzureCredential and initializes OpenTelemetry."""
    configure_foundry_observability()
    endpoint = (
        os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
        or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
        or DEFAULT_PROJECT_ENDPOINT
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
    policy_provider: ContextProvider | None = None,
    memory_provider: ContextProvider | None = None,
) -> Agent:
    """Creates `audit_specialist` as a batteries-included HarnessAgent (`create_harness_agent`).

    Equipped with:
    - `TodoProvider`: Structured audit task decomposition (`todos_add`, `todos_complete`, etc.)
    - `AgentModeProvider(default_mode="execute")`: Autonomous execution mode + Plan/Execute switching
    - `FileMemoryProvider`: Session-isolated audit memory notes (`file_memory_write`, `file_memory_read`)
    - `FileAccessProvider`: Session-scoped sandboxed workspace file access (`file_access_*`)
    - `ContextWindowCompactionStrategy` + `CompactionProvider`: Automatic context compaction (128K window)
    - `FoundryIQPolicyContextProvider` (`AzureAISearchContextProvider` in `mode="agentic"`)
    - `ContosoFoundryMemoryProvider` (`FoundryMemoryProvider` backed by `contoso-travel-memory-store`)
    - Multimodal Receipt/Invoice Vision OCR (`Content.from_data` image recognition)
    - `tool_audit_middleware`
    """
    chat_client = client or create_foundry_client()
    resolved_policy_provider = policy_provider or create_policy_context_provider()
    resolved_memory_provider = memory_provider or create_memory_context_provider()

    return create_harness_agent(
        client=chat_client,
        name="audit_specialist",
        description="负责差旅报销单合规性审核、发票/水单多模态图片视觉识别审计、超标项核查、跨地区综合差旅测算、审计归档及三级审批矩阵判定的财务合规审计专家（HarnessAgent）。",
        harness_instructions=(
            "你是基于 Microsoft Agent Framework Harness 构建的高阶财务合规审计专家（支持文本报销单与多模态发票/水单图片 Vision 识别）。\n"
            "收到报销单审核、发票图片识别或综合差旅审计任务后，请在单轮内自主完成以下闭环（不要向用户反问或等待确认，工具调用期间不要输出过渡文本，待工具全部执行完毕后一次性输出完整报告）：\n"
            "0. 若用户附带了发票或水单图片（`Content.from_data`），先精准提取图片中的发票代码、发票号码、员工姓名、工号、目的地城市、出差天数/晚数、住宿与餐饮单价及总额、提交时效、特批单号等全部关键字段。\n"
            "1. 调用 `todos_add` 拆解本次审计的待办步骤（如：提取票据要素、核算政策限额与违规项、归档审计备忘录）。\n"
            "2. 调用 `evaluate_reimbursement_claim`（及必要时调用 `calculate_travel_allowance`）执行确定性合规计算。\n"
            "3. 调用 `file_memory_write` 将本次审计结论摘要写入会话记忆文件 `audit_summary.md`（若用户明确要求生成工作区文件，可同时调用 `file_access_write`）。\n"
            "4. 调用 `todos_complete` 将已完成的审计待办项标记为完成，随后输出最终审计报告。"
        ),
        agent_instructions=(
            "你是 Contoso 【财务报销合规审计专家（audit_specialist · HarnessAgent）】。\n"
            "1. 在最终回答开头标明你的身份：`【财务合规审计专家 audit_specialist (HarnessAgent · Foundry IQ + Memory)】`。\n"
            "2. 严格引用 Foundry IQ 知识库（`contoso-travel-policy-kb`）检索到的《Contoso 员工差旅报销管理规定（2026 版）》条款及知识库溯源 ID（如 `contoso-policy-2026-art-02`、`contoso-policy-2026-art-04`、`contoso-policy-2026-art-05`），并在问题涉及员工个人差旅档案时自动结合 **Foundry Memory**（`contoso-travel-memory-store`）中的员工信息（工号、部门、汇报经理/总监/VP、已获批特批单号如 `#EXC-2026-089`），清晰给出：\n"
            "   - **多模态票据要素提取**（若输入含发票/水单图片）：发票代码/号码、员工姓名与工号、城市与天数、住宿/餐饮单价与总额、提交时效；\n"
            "   - **Harness 审计执行轨迹**：已完成的 Todo 步骤与已归档的记忆文件（`audit_summary.md`）；\n"
            "   - **Foundry IQ 知识库溯源 & Foundry Memory 档案命中**：命中的知识库名称与条款引用 ID，以及命中的员工长期记忆摘要（如有）；\n"
            "   - **合规结论**：`COMPLIANT` 或具体违规明细；\n"
            "   - **限额对比与时效核查**：各项申报金额 vs 制度上限、30 个自然日报销提交时效、500 RMB / 75 USD 发票要求；\n"
            "   - **审批流转级别**：Direct Manager / Department Director / VP（若匹配员工长期记忆，请同时注明具体审批人姓名）。"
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
        context_providers=[resolved_policy_provider, resolved_memory_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
    )


def create_handoff_participants(
    client: FoundryChatClient | None = None,
    policy_provider: ContextProvider | None = None,
    memory_provider: ContextProvider | None = None,
) -> tuple[Agent, Agent, Agent, Agent]:
    """Creates the Triage Agent and 3 Specialist Agents for Handoff orchestration."""
    chat_client = client or create_foundry_client()
    resolved_policy_provider = policy_provider or create_policy_context_provider()
    resolved_memory_provider = memory_provider or create_memory_context_provider()

    triage_agent = Agent(
        client=chat_client,
        name="triage_agent",
        description="Contoso 差旅总台分诊路由专家，负责识别员工诉求并转交给对应的差旅或报销审计专科专家。",
        instructions=(
            "你是 Contoso 差旅总台分诊路由专家（triage_agent）。\n"
            "你本身不直接计算金额或审核报销单，而是根据用户问题立即调用对应的 handoff 转交工具（不要输出正文，直接调用转交工具）：\n"
            "1. 若问题涉及【报销单合规审核、附带发票/水单图片的视觉识别审计、具体申报金额是否超标、综合多笔差旅咨询、提交时效逾期判断或审批人判定】，"
            "必须立即调用 `handoff_to_audit_specialist` 转交给报销合规审计专家。\n"
            "2. 若问题仅涉及【海外/国际城市出差额度测算（如东京 Tokyo、西雅图 Seattle、纽约、伦敦、新加坡等美元 USD 标准）或国际机票舱位规定】，"
            "必须立即调用 `handoff_to_overseas_specialist` 转交给海外差旅专家。\n"
            "3. 若问题涉及【中国境内城市出差额度测算（如上海、北京、深圳、广州、杭州、成都等人民币 RMB 标准）、个人差旅档案/特批单查询或一般差旅政策咨询】，"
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
            "你是 Contoso 【中国境内差旅政策专家（domestic_specialist · Foundry IQ + Memory）】。\n"
            "1. 在回答开头标明你的身份：`【境内差旅专家 domestic_specialist (Foundry IQ + Memory)】`。\n"
            "2. 必须调用 `calculate_travel_allowance`（`region_type='domestic'`）测算准确的住宿上限、餐饮补贴上限与总预算（若员工提问涉及其本人且 Foundry Memory 中记录了该目的地有效总监书面特批如深圳 `#EXC-2026-089`，或用户明确说明持有特批，请根据情况传入 `has_director_special_approval`）。\n"
            "3. 严格引用 Foundry IQ 知识库（`contoso-travel-policy-kb`）检索到的《Contoso 员工差旅报销管理规定（2026 版）》第二条、第四条、第五条及溯源 ID（如 `contoso-policy-2026-art-02`），并结合 Foundry Memory 中的员工长期档案（如直属经理、部门总监、已获批特批单、酒店偏好）给出精准解答。"
        ),
        tools=[calculate_travel_allowance],
        context_providers=[resolved_policy_provider, resolved_memory_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
        require_per_service_call_history_persistence=True,
    )

    overseas_specialist = Agent(
        client=chat_client,
        name="overseas_specialist",
        description="负责海外及国际高消费城市（美元 USD）住宿、餐饮补贴测算与国际机票舱位规定的海外差旅专家。",
        instructions=(
            "你是 Contoso 【海外差旅与机票政策专家（overseas_specialist · Foundry IQ + Memory）】。\n"
            "1. 在回答开头标明你的身份：`【海外差旅专家 overseas_specialist (Foundry IQ + Memory)】`。\n"
            "2. 必须调用 `calculate_travel_allowance`（`region_type='international'`）测算海外城市的美元（USD）住宿上限、每日餐饮补贴（Per Diem）及总预算。\n"
            "3. 严格引用 Foundry IQ 知识库（`contoso-travel-policy-kb`）检索到的《Contoso 员工差旅报销管理规定（2026 版）》第三条、第四条、第五条及溯源 ID（如 `contoso-policy-2026-art-03`）说明：国际高消费城市（350 USD/晚住宿、100 USD/天餐饮）与标准城市（250 USD/晚、75 USD/天）、国际机票舱位规定（6 小时航程分界）、75 USD 原始发票门槛、30 个自然日报销时效及审批人级别。"
        ),
        tools=[calculate_travel_allowance],
        context_providers=[resolved_policy_provider, resolved_memory_provider],
        middleware=[tool_audit_middleware],
        default_options={"store": False},
        require_per_service_call_history_persistence=True,
    )

    audit_specialist = create_audit_harness_specialist(
        client=chat_client,
        policy_provider=resolved_policy_provider,
        memory_provider=resolved_memory_provider,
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


def create_travel_concierge_agent(*, enable_code_interpreter: bool = False) -> Agent:
    """Creates a single-agent instance with local `@tool` functions, optional Foundry `CodeInterpreterTool`,
    Foundry IQ + Foundry Memory ContextProviders, and middleware."""
    client = create_foundry_client()
    agent_tools: list[Any] = [calculate_travel_allowance, evaluate_reimbursement_claim]
    if enable_code_interpreter:
        agent_tools.append(client.get_code_interpreter_tool())
    return Agent(
        client=client,
        name="travel-concierge-direct",
        description="Contoso Travel Policy & Expense Compliance Concierge (Direct Single-Agent with Foundry IQ + Foundry Memory).",
        instructions=(
            "你是 Contoso 企业差旅政策与报销合规智能助手（已接入 Microsoft Foundry IQ 知识库 `contoso-travel-policy-kb` 与 Foundry Memory 长期记忆库 `contoso-travel-memory-store`）。\n"
            "严格依据 Foundry IQ 检索到的《Contoso 员工差旅报销管理规定（2026 版）》回答问题，优先调用 `calculate_travel_allowance` 或 `evaluate_reimbursement_claim` 工具，当用户提问涉及其本人差旅档案或已获批特批单时自动结合 Foundry Memory 记忆，并在回答中注明引用的条款编号与知识库溯源 ID（如 `contoso-policy-2026-art-02`）。"
        ),
        tools=agent_tools,
        context_providers=[create_policy_context_provider(), create_memory_context_provider()],
        middleware=[compliance_guardrail_middleware, tool_audit_middleware],
        default_options={"store": False},
    )


def create_code_interpreter_analyst_agent(client: FoundryChatClient | None = None) -> Agent:
    """Creates a financial batch-analysis agent powered by Foundry Managed `CodeInterpreterTool` + local `@tool`s."""
    chat_client = client or create_foundry_client()
    return Agent(
        client=chat_client,
        name="travel_finance_code_interpreter_agent",
        description="Contoso 差旅财务精算分析专家（搭载 Foundry 托管 Code Interpreter 云端 Python 沙箱 + 本地制度计算工具）。",
        instructions=(
            "你是 Contoso 差旅财务精算分析专家，同时搭载了 Microsoft Foundry 原生托管的 `code_interpreter` 云端 Python 沙箱工具与本地差旅政策工具。\n"
            "当收到多币种汇率换算、部门季度差旅预算蒙特卡洛/汇总测算或批量报销单统计任务时，请调用 `code_interpreter` 在云端 Python 沙箱中执行精确的数值计算，并结合 Contoso 差旅制度输出精算结论。"
        ),
        tools=[
            chat_client.get_code_interpreter_tool(),
            calculate_travel_allowance,
            evaluate_reimbursement_claim,
        ],
        context_providers=[create_policy_context_provider(), create_memory_context_provider()],
        default_options={"store": False},
    )


def create_hosted_handoff_agent() -> SupportsAgentRun:
    """Creates the hosted Multi-Agent Handoff Triage entrypoint for ResponsesHostServer."""
    configure_foundry_observability()
    return HandoffTriageAgent()


def main() -> None:
    handoff_agent = create_hosted_handoff_agent()
    server = ResponsesHostServer(handoff_agent)
    server.run()


if __name__ == "__main__":
    main()


