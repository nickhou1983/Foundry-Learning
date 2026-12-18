#!/usr/bin/env python3
"""本地静态校验与发布后回读校验工具（适配 Copilot Harness / Managed Harness Agent）。"""

from __future__ import annotations

import json
import pathlib
import sys
from typing import Any

import yaml

VALID_HARNESS_TYPES = {"microsoft_copilot_preview", "github_copilot_preview"}
VALID_TOOLSET_TYPES = {"microsoft_copilot_toolset_preview", "github_copilot_toolset_preview"}
VALID_COPILOT_BUILTINS = {"filesystem_read", "filesystem_write", "shell", "web", "subagents"}
FORBIDDEN_HOSTED_FIELDS = {
    "codeConfiguration",
    "language",
    "runtime",
    "entryPoint",
    "docker",
    "container",
    "image",
    "protocols",
}


def validate_managed_harness_service(service_key: str, service_cfg: dict[str, Any]) -> list[str]:
    """校验 azure.yaml 中单个 Managed Harness Agent 服务定义的合法性。"""
    errors: list[str] = []

    if service_cfg.get("host") != "azure.ai.agent":
        errors.append(f"[{service_key}] host 必须为 'azure.ai.agent'")
    if service_cfg.get("kind") != "prompt":
        errors.append(f"[{service_key}] Managed Harness Agent 的 kind 必须为 'prompt'")
    if service_cfg.get("name") and service_cfg.get("name") != service_key:
        errors.append(
            f"[{service_key}] 服务键名 '{service_key}' 与内部 name '{service_cfg.get('name')}' 不一致（会导致 postdeploy 找不到版本）"
        )

    forbidden_found = FORBIDDEN_HOSTED_FIELDS.intersection(service_cfg.keys())
    if forbidden_found:
        errors.append(f"[{service_key}] 严禁包含 Hosted Agent 专属字段: {sorted(forbidden_found)}")

    harness = service_cfg.get("harness")
    if not isinstance(harness, dict) or harness.get("type") not in VALID_HARNESS_TYPES:
        errors.append(f"[{service_key}] harness.type 必须为 {sorted(VALID_HARNESS_TYPES)} 之一")

    for idx, skill in enumerate(service_cfg.get("skills", []) or []):
        if not isinstance(skill, dict) or not skill.get("name") or not str(skill.get("version", "")).strip():
            errors.append(f"[{service_key}] skills[{idx}] 必须同时包含非空的 name 与不可变 version 字符串")

    for idx, tool in enumerate(service_cfg.get("tools", []) or []):
        if not isinstance(tool, dict) or not tool.get("type"):
            errors.append(f"[{service_key}] tools[{idx}] 缺少有效的 type 字段")
            continue

        tool_type = tool["type"]
        if tool_type in VALID_TOOLSET_TYPES:
            allowed_keys = {"type", "defaultConfig", "configs"}
            extra_keys = set(tool.keys()) - allowed_keys
            if extra_keys:
                errors.append(f"[{service_key}] {tool_type} 包含未知字段: {sorted(extra_keys)}")

            default_cfg = tool.get("defaultConfig")
            if default_cfg is not None:
                if (
                    not isinstance(default_cfg, dict)
                    or set(default_cfg.keys()) != {"enabled"}
                    or not isinstance(default_cfg.get("enabled"), bool)
                ):
                    errors.append(f"[{service_key}] defaultConfig 必须仅包含布尔值字段 enabled")

            seen_names: set[str] = set()
            for c_idx, cfg in enumerate(tool.get("configs", []) or []):
                if not isinstance(cfg, dict) or set(cfg.keys()) != {"name", "enabled"}:
                    errors.append(f"[{service_key}] configs[{c_idx}] 必须仅包含 name 和 enabled 字段")
                    continue
                c_name = cfg.get("name")
                c_enabled = cfg.get("enabled")
                if c_name not in VALID_COPILOT_BUILTINS:
                    errors.append(
                        f"[{service_key}] configs[{c_idx}].name '{c_name}' 非法，允许值: {sorted(VALID_COPILOT_BUILTINS)}"
                    )
                if c_name in seen_names:
                    errors.append(f"[{service_key}] configs 中存在重复的工具名 '{c_name}'")
                seen_names.add(c_name)
                if not isinstance(c_enabled, bool):
                    errors.append(f"[{service_key}] configs[{c_idx}].enabled 必须为布尔值")

    return errors


def verify_published_harness_definition(
    published_def: dict[str, Any],
    expected_harness_type: str = "microsoft_copilot_preview",
    expected_skills: dict[str, str] | None = None,
) -> dict[str, Any]:
    """校验远端已发布的 Copilot Harness Agent 定义是否符合发布验收契约。"""
    checks: dict[str, bool] = {
        "kind_is_prompt": published_def.get("kind") == "prompt",
        "harness_preserved": (published_def.get("harness") or {}).get("type") == expected_harness_type,
        "no_hosted_fields": not any(
            k in published_def for k in ("codeConfiguration", "docker", "container", "protocols")
        ),
    }

    if expected_skills:
        remote_skills = {
            s.get("name"): str(s.get("version"))
            for s in (published_def.get("skills") or [])
            if isinstance(s, dict)
        }
        checks["skills_pinned_exact"] = all(
            remote_skills.get(name) == str(ver) for name, ver in expected_skills.items()
        )

    return {
        "passed": all(checks.values()),
        "checks": checks,
    }


def main() -> int:
    manifest_path = (
        pathlib.Path(sys.argv[1])
        if len(sys.argv) > 1
        else pathlib.Path(__file__).resolve().parent.parent / "azure.yaml"
    )
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    services = data.get("services") or {}
    if not services:
        print(f"[ERROR] {manifest_path} 中未找到 services 定义", file=sys.stderr)
        return 1

    all_errors: list[str] = []
    for svc_key, svc_cfg in services.items():
        all_errors.extend(validate_managed_harness_service(svc_key, svc_cfg))

    if all_errors:
        print(json.dumps({"valid": False, "errors": all_errors}, ensure_ascii=False, indent=2))
        return 1

    print(
        json.dumps(
            {
                "valid": True,
                "manifest": str(manifest_path),
                "services_checked": list(services.keys()),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
