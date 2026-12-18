#!/usr/bin/env python3
"""通过 Responses API 执行 weather-itinerary-copilot 双轮端到端冒烟验证（查天气排行程 + 暴雨改签）。"""

from __future__ import annotations

import json
import os
import sys


def run_weather_itinerary_quickstart(agent_name: str = "weather-itinerary-copilot") -> dict:
    """执行‘查天气排行程’快速入门案例的双轮端到端验证。"""
    from azure.ai.projects import AIProjectClient
    from azure.identity import DefaultAzureCredential

    endpoint = os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    if not endpoint:
        raise RuntimeError("请先设置环境变量 AZURE_AI_PROJECT_ENDPOINT")

    project_client = AIProjectClient(
        endpoint=endpoint,
        credential=DefaultAzureCredential(),
    )
    openai_client = project_client.get_openai_client()
    common_headers = {"Foundry-Features": "MicrosoftCopilot=V1Preview"}
    agent_ref = {"agent_reference": {"name": agent_name, "type": "agent_reference"}}

    # 第 1 轮：查询上海与杭州天气，生成 3 天差旅行程单并写入云端沙盒 itinerary_plan.md
    turn1_prompt = (
        "我计划未来 3 天去上海（Day 1-2）和杭州（Day 3）出差拜访客户并顺道考察园区。"
        "请先调用天气接口查询两地未来 3 天的真实温度和降水概率，"
        "帮我制定一份包含晴雨备选方案的 3 天行程表，并保存到沙盒文件 itinerary_plan.md 中。"
    )
    resp1 = openai_client.responses.create(
        input=turn1_prompt,
        extra_body=agent_ref,
        extra_headers=common_headers,
    )

    # 第 2 轮：传入 previous_response_id，验证跨轮次读取沙盒文件并应对突发暴雨改签
    turn2_prompt = (
        "收到！现在气象台临时发布预警：Day 3 杭州下午将有强雷暴大雨（降水概率升至 85%）。"
        "请先用 filesystem_read 读取刚才保存在沙盒里的 itinerary_plan.md，"
        "将 Day 3 下午的西湖周边户外考察改为‘杭州未来科技城室内展厅与客户总部复盘会’，"
        "用 filesystem_write 更新 itinerary_plan.md，并输出修改后的 Day 3 行程。"
    )
    resp2 = openai_client.responses.create(
        input=turn2_prompt,
        previous_response_id=resp1.id,
        extra_body=agent_ref,
        extra_headers=common_headers,
    )

    return {
        "turn1_response_id": resp1.id,
        "turn1_output": getattr(resp1, "output_text", ""),
        "turn2_response_id": resp2.id,
        "turn2_output": getattr(resp2, "output_text", ""),
    }


if __name__ == "__main__":
    target_agent = sys.argv[1] if len(sys.argv) > 1 else "weather-itinerary-copilot"
    result = run_weather_itinerary_quickstart(target_agent)
    print(json.dumps(result, ensure_ascii=False, indent=2))
