import asyncio
import logging
import os
import re
import shutil
from pathlib import Path

from azure.ai.agentserver.responses import (
    CreateResponse,
    ResponseContext,
    ResponseEventStream,
    ResponsesAgentServerHost,
    ResponsesServerOptions,
    TextResponse,
)
from azure.core.exceptions import AzureError
from azure.identity.aio import DefaultAzureCredential

from harness import OpenCode, TurnError

LOG = logging.getLogger(__name__)
MODEL_SCOPE = "https://cognitiveservices.azure.com/.default"


def build_app(harness: OpenCode, *, hosted: bool) -> ResponsesAgentServerHost:
    os.environ["OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT"] = "false"
    app = ResponsesAgentServerHost(options=ResponsesServerOptions(default_model=harness.deployment))

    @app.response_handler
    async def handler(request: CreateResponse, context: ResponseContext, cancel: asyncio.Event):
        try:
            caller = context.platform_context.user_id_key
            if hosted and not caller:
                raise TurnError("A trusted Foundry caller identity is required.")
            if request.get("background"):
                raise TurnError("Background turns are not supported by this pilot.")
            items = await context.get_input_items(resolve_references=False)
            if not items or any(
                item.get("type") != "message"
                or item.get("role") != "user"
                or not item.get("content")
                or any(part.get("type") != "input_text" for part in item["content"])
                for item in items
            ):
                raise TurnError("Only user text input is supported.")
            prompt = await context.get_input_text(resolve_references=False)
            text = await harness.turn(
                prompt, caller, context.conversation_id or context.conversation_chain_id,
                cancel, context.shutdown,
            )
        except TurnError as error:
            message = str(error)
            LOG.warning("OpenCode request failed: %s", message)

            async def failure():
                events = ResponseEventStream(response_id=context.response_id, request=request)
                yield events.emit_created()
                yield events.emit_failed(message=message)

            return failure()
        return TextResponse(context, request, text=text)

    return app


async def model_token() -> str:
    try:
        async with DefaultAzureCredential() as credential:
            value = (await credential.get_token(MODEL_SCOPE)).token
    except AzureError:
        raise TurnError("Could not obtain an Entra token for Azure OpenAI.") from None
    if not value:
        raise TurnError("Entra returned an empty token for Azure OpenAI.")
    return value


def main() -> None:
    hosted = os.environ.get("FOUNDRY_HOSTING_ENVIRONMENT") == "1"
    base_url = os.environ.get("AZURE_OPENAI_BASE_URL", "").rstrip("/")
    if not re.fullmatch(r"https://[a-z0-9][a-z0-9-]*\.openai\.azure\.com/openai/v1", base_url):
        raise SystemExit("AZURE_OPENAI_BASE_URL must be an Azure OpenAI HTTPS /openai/v1 endpoint.")
    deployment = os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME", "")
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", deployment):
        raise SystemExit("Set AZURE_AI_MODEL_DEPLOYMENT_NAME to the deployed model name.")

    if hosted:
        root = Path(os.environ["HOME"]) / ".opencode-hosted"
        binary = "/usr/local/bin/opencode"
    else:
        local_root = os.environ.get("OPENCODE_SESSION_ROOT")
        if not local_root:
            raise SystemExit("Set OPENCODE_SESSION_ROOT to a dedicated local scratch directory.")
        root = Path(local_root).resolve()
        binary = shutil.which("opencode")
        if not binary:
            raise SystemExit("Install OpenCode or add its executable to PATH.")

    app = build_app(OpenCode(root, binary, base_url, deployment, model_token), hosted=hosted)
    app.run(host="0.0.0.0" if hosted else "127.0.0.1")


if __name__ == "__main__":
    main()
