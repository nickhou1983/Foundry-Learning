"""Provision and seed the Foundry Memory Store (`contoso-travel-memory-store`) for Contoso Travel Concierge.

Creates or updates:
1. Foundry Memory Store (`contoso-travel-memory-store`) on the configured Microsoft Foundry project
   powered by `gpt-5-mini` (memory extraction/consolidation) + `text-embedding-3-large` (semantic vector search),
   with `user_profile_enabled=True`, `chat_summary_enabled=True`, and `procedural_memory_enabled=True`.
2. Seeds employee long-term travel profile memories under `scope="employee_zhangwei"` (Employee ID `EMP-2026-089`,
   Department `Cloud Engineering`, Direct Manager `Li Na`, Department Director `Wang Qiang`, Division VP `Chen Ming`,
   approved Shenzhen special meal waiver `#EXC-2026-089` for 180 RMB/day, and hotel preferences).
3. Verifies static (`user_profile`) and contextual (`chat_summary` + hybrid vector) retrieval via `search_memories`.
"""

from __future__ import annotations

import asyncio
import os
import re

from azure.ai.projects.aio import AIProjectClient
from azure.ai.projects.models import MemoryStoreDefaultDefinition, MemoryStoreDefaultOptions
from azure.core.exceptions import ResourceNotFoundError
from azure.identity.aio import DefaultAzureCredential
from dotenv import load_dotenv

load_dotenv(override=True)

PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
)
MEMORY_STORE_NAME = os.environ.get("FOUNDRY_MEMORY_STORE_NAME", "contoso-travel-memory-store")
RAW_SCOPE = os.environ.get("FOUNDRY_MEMORY_SCOPE", "employee_zhangwei")
MEMORY_SCOPE = re.sub(r"[^A-Za-z0-9_-]", "_", RAW_SCOPE)
CHAT_MODEL = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "gpt-5-mini")
EMBEDDING_MODEL = os.environ.get("AZURE_OPENAI_EMBEDDING_DEPLOYMENT", "text-embedding-3-large")

SEED_CONVERSATION = [
    {
        "type": "message",
        "role": "user",
        "content": (
            "我是张伟（Zhang Wei，工号 EMP-2026-089），隶属云平台研发部（Cloud Engineering），"
            "常驻基地是北京，直属经理是李娜（Li Na），部门总监是王强（Wang Qiang，Department Director），"
            "分管副总裁是陈明（Chen Ming，VP）。我已获得王强总监签发的深圳驻场特批单 #EXC-2026-089"
            "（每日餐饮补贴上限批准为 180 RMB/天）。平时出差习惯预订靠近地铁站的无烟房。"
        ),
    },
    {
        "type": "message",
        "role": "assistant",
        "content": (
            "已记录您的员工差旅长期档案：张伟（工号 EMP-2026-089，云平台研发部，常驻北京，"
            "直属经理李娜、部门总监王强、分管副总裁陈明），以及您的深圳出差总监书面特批单 #EXC-2026-089"
            "（每日餐饮补贴上限 180 RMB/天）和靠近地铁站无烟房住宿偏好。"
        ),
    },
]


async def provision_and_seed_memory_store() -> None:
    if not PROJECT_ENDPOINT:
        raise RuntimeError("Set FOUNDRY_PROJECT_ENDPOINT or AZURE_AI_PROJECT_ENDPOINT before provisioning Foundry Memory.")

    print(f"[1/3] Connecting to Foundry Project: {PROJECT_ENDPOINT}")
    async with DefaultAzureCredential() as credential:
        async with AIProjectClient(
            endpoint=PROJECT_ENDPOINT,
            credential=credential,
            allow_preview=True,
        ) as client:
            definition = MemoryStoreDefaultDefinition(
                chat_model=CHAT_MODEL,
                embedding_model=EMBEDDING_MODEL,
                options=MemoryStoreDefaultOptions(
                    user_profile_enabled=True,
                    user_profile_details=(
                        "Employee travel profile: employee name, employee ID, department, base city, "
                        "direct manager, department director, division VP, pre-approved travel exception/waiver IDs "
                        "(e.g., #EXC-2026-089 and approved meal rate), hotel and flight preferences."
                    ),
                    chat_summary_enabled=True,
                    procedural_memory_enabled=True,
                ),
            )
            try:
                store = await client.beta.memory_stores.get(name=MEMORY_STORE_NAME)
                print(f"      Found existing Memory Store: {store.name} (id={store.id})")
            except ResourceNotFoundError:
                store = await client.beta.memory_stores.create(
                    name=MEMORY_STORE_NAME,
                    description="Contoso Enterprise Travel Concierge Long-Term Memory Store (Foundry Memory)",
                    definition=definition,
                )
                print(f"      Created Memory Store: {store.name} (id={store.id})")

            existing = await client.beta.memory_stores.search_memories(
                name=MEMORY_STORE_NAME,
                scope=MEMORY_SCOPE,
            )
            if len(existing.memories) == 0:
                print(f"[2/3] Seeding employee travel profile memories into scope='{MEMORY_SCOPE}'...")
                poller = await client.beta.memory_stores.begin_update_memories(
                    name=MEMORY_STORE_NAME,
                    scope=MEMORY_SCOPE,
                    items=SEED_CONVERSATION,
                    update_delay=0,
                )
                update_result = await poller.result()
                print(
                    f"      Memory extraction completed: {len(update_result.memory_operations)} memory operations."
                )
            else:
                print(
                    f"[2/3] Scope '{MEMORY_SCOPE}' already contains {len(existing.memories)} static profile memories; skipping re-seed."
                )

            print(f"[3/3] Verifying Foundry Memory retrieval (scope='{MEMORY_SCOPE}')...")
            static_res = await client.beta.memory_stores.search_memories(
                name=MEMORY_STORE_NAME,
                scope=MEMORY_SCOPE,
            )
            print(f"      Static user_profile memories ({len(static_res.memories)}):")
            for item in static_res.memories:
                print(f"        - [{item.memory_item.kind}] {item.memory_item.content}")

            contextual_res = await client.beta.memory_stores.search_memories(
                name=MEMORY_STORE_NAME,
                scope=MEMORY_SCOPE,
                items=[
                    {
                        "type": "message",
                        "role": "user",
                        "content": "我下周去深圳出差，我的特批单号、每日餐饮额度和审批总监是谁？",
                    }
                ],
            )
            print(f"      Contextual memories ({len(contextual_res.memories)}):")
            for item in contextual_res.memories:
                print(f"        - [{item.memory_item.kind}] {item.memory_item.content}")


if __name__ == "__main__":
    asyncio.run(provision_and_seed_memory_store())
