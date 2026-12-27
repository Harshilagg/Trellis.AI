"""Adapter: run trellis_evals' llm_judge (versioned prompt, strict JSON) on a data ChatModel."""

from __future__ import annotations

from trellis_cli.grading import EvalsCaseGrader
from trellis_data.domain.errors import ModelCallError
from trellis_data.domain.ports import CaseGrader, ChatModel
from trellis_evals.adapters.graders import BUILTIN_GRADERS, LLM_JUDGE
from trellis_evals.adapters.graders.llm_judge import llm_judge_factory
from trellis_evals.adapters.judges.openai_judge import OpenAIJudge
from trellis_evals.domain.errors import TargetError
from trellis_evals.domain.models import TargetRequest, TargetResponse


class ChatModelTarget:
    """trellis_evals Target backed by a trellis_data ChatModel.

    A failed call becomes TargetError (the judge records it as undecided); a daily cap is
    not caught, so it reaches the cross-check, which stops judging for the run.
    """

    def __init__(self, chat: ChatModel) -> None:
        self._chat = chat

    @property
    def name(self) -> str:
        """The chat model's name."""
        return self._chat.name

    async def send(self, request: TargetRequest) -> TargetResponse:
        """Forward the messages; return the reply text."""
        try:
            return TargetResponse(text=await self._chat.complete(request.messages))
        except ModelCallError as exc:
            raise TargetError(str(exc)) from exc


def judging_grader(chat: ChatModel) -> CaseGrader:
    """Code graders plus llm_judge on the given model."""
    judge = OpenAIJudge(ChatModelTarget(chat), chat.name)
    return EvalsCaseGrader({**dict(BUILTIN_GRADERS), LLM_JUDGE: llm_judge_factory(judge)})
