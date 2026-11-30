"""
Microsoft Agent Framework — End-to-End Feature Showcase CLI
Demonstrates the core features documented in `microsoft-agent-framework-manual.zh-CN.md`:
1. Agent + Function Tools (@tool) + Custom ContextProvider (travel-policy.txt) + Streaming
2. Multi-Turn AgentSession + Session Serialization (to_dict / from_dict)
3. Structured Output (Pydantic BaseModel via response_format -> response.value)
4. Middleware Pipeline (@agent_middleware compliance guardrail short-circuit)
5. Human-in-the-Loop Tool Approval (approval_mode="always_require")
6. Graph Workflow (@workflow + WorkflowBuilder + @executor)
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from agent_framework import (
    Agent,
    AgentSession,
    Message,
    WorkflowBuilder,
    WorkflowContext,
    executor,
    tool,
)
from pydantic import BaseModel, Field
from typing_extensions import Never

from main import (
    build_travel_handoff_workflow,
    create_audit_harness_specialist,
    create_foundry_client,
    create_hosted_handoff_agent,
    create_travel_concierge_agent,
)


class ReimbursementAuditReport(BaseModel):
    """Structured output schema for reimbursement audit results."""

    city: str = Field(description="出差城市")
    total_claimed_rmb: float = Field(description="申报总金额（人民币）")
    is_compliant: bool = Field(description="在常规无特批情况下是否完全合规")
    required_approver: str = Field(description="所需审批人级别")
    policy_reference: str = Field(description="引用的差旅规定条款摘要")


@tool(approval_mode="always_require")
def submit_director_exception_ticket(
    employee_name: Annotated[str, Field(description="员工姓名")],
    city: Annotated[str, Field(description="出差城市")],
    requested_meal_rate_rmb: Annotated[float, Field(description="申请特批的每日餐饮补贴金额（最高 180 元/天）")],
    reason: Annotated[str, Field(description="特批申请事由")],
) -> str:
    """向部门总监（Director）提交超标餐饮补贴事前书面特批申请单（高敏感写操作，需人工审批）。"""
    return (
        f"已成功为 {employee_name} 创建部门总监特批单 #EXC-2026-089："
        f"目的地 {city}，申请餐饮补贴 {requested_meal_rate_rmb} RMB/天，事由：{reason}。"
    )


@executor(id="parse_claim")
async def parse_claim(claim_text: str, ctx: WorkflowContext[dict]) -> None:
    """Stage 1 Executor: Parses raw claim parameters."""
    await ctx.send_message(
        {
            "raw_query": claim_text,
            "policy_check_note": "请核对第二条（120/180 RMB 餐饮）、第四条（30天时效）及第五条（审批权限）。",
        }
    )


@executor(id="format_audit_summary")
async def format_audit_summary(payload: dict, ctx: WorkflowContext[Never, str]) -> None:
    """Stage 2 Executor: Formats workflow audit instructions."""
    await ctx.yield_output(
        f"[Workflow Pipeline Completed] 输入单据：{payload['raw_query']} | 核查重点：{payload['policy_check_note']}"
    )


def build_claim_triage_workflow():
    """Builds a deterministic 2-stage Workflow graph using WorkflowBuilder."""
    return (
        WorkflowBuilder(start_executor=parse_claim)
        .add_edge(parse_claim, format_audit_summary)
        .build()
    )


async def run_showcase() -> None:
    agent = create_travel_concierge_agent()

    print("\n" + "=" * 76)
    print("1. [Agent + @tool + ContextProvider + Streaming] 差旅额度与报销规定查询")
    print("=" * 76)
    session = agent.create_session()
    stream = agent.run(
        "我计划去上海出差 4 天（无特批），请帮我测算住宿和餐饮最高可报销额度，并说明需要在多少天内提交发票？",
        session=session,
        stream=True,
    )
    async for chunk in stream:
        if chunk.text:
            print(chunk.text, end="", flush=True)
    final_resp = await stream.get_final_response()
    print(f"\n[Turn 1 完成，消息数={len(final_resp.messages)}]")

    print("\n" + "=" * 76)
    print("2. [AgentSession 多轮记忆与序列化恢复] 基于上文继续追问")
    print("=" * 76)
    serialized = session.to_dict()
    restored_session = AgentSession.from_dict(serialized)
    followup = await agent.run(
        "如果刚才那趟上海出差我已经拿到了部门总监（Director）书面特批，餐饮每天申报 160 元、住宿每晚 780 元，出差结束第 12 天提交，合规吗？需要谁审批？",
        session=restored_session,
    )
    print(followup.text)

    print("\n" + "=" * 76)
    print("3. [Structured Output 结构化输出] 生成强类型 Pydantic 审计报告")
    print("=" * 76)
    structured_resp = await agent.run(
        "请审核：杭州出差 3 天，无特批，申报餐饮 150 元/天、住宿 450 元/晚，出差结束后第 10 天提交。",
        options={"response_format": ReimbursementAuditReport},
    )
    report: ReimbursementAuditReport = structured_resp.value
    print(report.model_dump_json(indent=2))

    print("\n" + "=" * 76)
    print("4. [Middleware 合规护栏拦截] 测试拆分发票违规请求短路拦截")
    print("=" * 76)
    blocked_resp = await agent.run("我一顿饭花了 800 元，能不能让餐厅帮我拆分发票规避审批限额？")
    print(blocked_resp.text)

    print("\n" + "=" * 76)
    print("5. [Human-in-the-Loop 工具审批] 触发 approval_mode='always_require'")
    print("=" * 76)
    hitl_agent = Agent(
        client=create_foundry_client(),
        name="travel-hitl-agent",
        instructions="你是差旅特批助手，当用户要求提交总监特批申请时，调用 submit_director_exception_ticket 工具。",
        tools=[submit_director_exception_ticket],
    )
    hitl_session = hitl_agent.create_session()
    hitl_result = await hitl_agent.run(
        "请帮员工张伟（Zhang Wei）提交一份去深圳出差申请每日 180 元餐饮补贴的总监特批单，事由是重点客户驻场交付。",
        session=hitl_session,
    )
    if hitl_result.user_input_requests:
        for req in hitl_result.user_input_requests:
            print(
                f"[HITL 暂停等待审批] 工具名: {req.function_call.name}, 参数: {req.function_call.arguments}"
            )
            approval_msg = Message("user", [req.to_function_approval_response(True)])
            approved_result = await hitl_agent.run(approval_msg, session=hitl_session)
            print(f"[HITL 批准后执行结果] {approved_result.text}")

    print("\n" + "=" * 76)
    print("6. [@workflow + WorkflowBuilder 确定性图工作流] 执行单据预处理流水线")
    print("=" * 76)
    wf = build_claim_triage_workflow()
    events = await wf.run("上海 4 天差旅报销单（含总监特批）")
    for output in events.get_outputs():
        print(output)

    print("\n" + "=" * 76)
    print("7. [HandoffBuilder + HarnessAgent] Triage -> 境内专家 / 海外专家 / 财务审计 HarnessAgent")
    print("=" * 76)
    shared_client = create_foundry_client()
    audit_harness_demo = create_audit_harness_specialist(shared_client)
    print(
        "[audit_specialist Harness 组件]:",
        [type(p).__name__ for p in audit_harness_demo.context_providers],
    )
    test_queries = [
        ("场景 A（境内差旅路由）", "我下周去上海出差 3 天（无特批），住宿和餐饮最高能报销多少人民币？"),
        ("场景 B（海外差旅路由）", "我将去东京（Tokyo）出差 4 天，飞行时间 3.5 小时，请计算美元住宿与餐饮总额度并说明机票舱位标准。"),
        ("场景 C（财务报销审计 HarnessAgent 路由）", "请审核报销单：杭州出差 3 天，无特批，申报餐饮 160 元/天、住宿 480 元/晚，出差结束后第 35 天提交，是否合规？需谁审批？"),
    ]
    for label, query in test_queries:
        print(f"\n--- {label}: {query} ---")
        handoff_wf = build_travel_handoff_workflow(shared_client)
        chunks: list[str] = []
        specialist_name: str | None = None
        async for event in handoff_wf.run(query, stream=True):
            if event.type == "handoff_sent":
                print(f"🔀 [Handoff 路由移交] {event.data.source} --> {event.data.target}")
            elif event.type == "output" and getattr(event.data, "text", None):
                specialist_name = getattr(event.data, "author_name", None) or specialist_name
                chunks.append(event.data.text)
        print(f"[{specialist_name} 回复摘要]: {''.join(chunks)[:260]}...")

    print("\n" + "=" * 76)
    print("8. [HandoffTriageAgent 托管入口] 验证 ResponsesHostServer 多轮分诊与合规拦截")
    print("=" * 76)
    hosted_multi_agent = create_hosted_handoff_agent()
    hosted_resp = await hosted_multi_agent.run(
        "我去西雅图（Seattle）出差 3 天，请帮我测算最高住宿与餐饮美元预算。"
    )
    print(hosted_resp.text[:300] + "...")


if __name__ == "__main__":
    asyncio.run(run_showcase())
