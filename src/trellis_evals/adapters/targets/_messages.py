"""Helpers shared by targets for turning a TargetRequest into chat messages."""

from __future__ import annotations

from trellis_evals.domain.enums import Role
from trellis_evals.domain.models import Message, TargetRequest

CONTEXT_HEADER = "Use the following retrieved context to answer.\n\n"


def render_context(context: list[str]) -> str:
    """Number each retrieved passage so answers can cite them."""
    return "\n\n".join(f"[{i}] {passage}" for i, passage in enumerate(context, start=1))


def with_context(request: TargetRequest) -> list[Message]:
    """Return messages with retrieved context injected as a system message.

    Context goes after any existing system prompt and before the user turns, which is how
    a typical RAG app assembles its prompt.
    """
    if not request.context:
        return list(request.messages)
    context_message = Message(
        role=Role.SYSTEM, content=CONTEXT_HEADER + render_context(request.context)
    )
    systems = [m for m in request.messages if m.role is Role.SYSTEM]
    others = [m for m in request.messages if m.role is not Role.SYSTEM]
    return [*systems, context_message, *others]


def to_openai(messages: list[Message]) -> list[dict[str, str]]:
    """Serialize messages in OpenAI chat format."""
    return [{"role": m.role.value, "content": m.content} for m in messages]
