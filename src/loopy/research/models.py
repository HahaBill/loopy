"""Teacher and student for the web-to-Notion research workflow."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from copy import copy
from dataclasses import dataclass, field
from typing import Annotated

from openai import APIConnectionError, APIError, APIStatusError, AsyncOpenAI, DefaultAsyncHttpxClient
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from .context import SUMMARY_SYSTEM, Conversation

NEBIUS_URL = "https://api.tokenfactory.nebius.com/v1"
DEFAULT_TEACHER = "zai-org/GLM-5.3"
DEFAULT_STUDENT = "MiniMaxAI/MiniMax-M3.1-Flash"
REQUEST_TIMEOUT = 90.0


def _minimax_schema(value):
    """Nebius's MiniMax tool grammar cannot compile string length constraints."""
    if isinstance(value, dict):
        return {k: _minimax_schema(v) for k, v in value.items() if k not in {"minLength", "maxLength"}}
    if isinstance(value, list):
        return [_minimax_schema(item) for item in value]
    return value


class Playbook(BaseModel):
    """A validated, topic-independent skill that can be saved across sessions."""

    model_config = ConfigDict(extra="forbid", strict=True)
    instructions: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    sections: Annotated[
        list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\r\n{}]+$")]],
        Field(min_length=1, max_length=5),
    ]
    max_searches: Annotated[int, Field(ge=1, le=3)]
    search_template: str = "{query}"
    section_template: str = "## {heading}\n\n{text} {citations}"

    @field_validator("search_template")
    @classmethod
    def valid_search_template(cls, value: str) -> str:
        if (len(value) > 140 or value.count("{query}") != 1
                or not re.fullmatch(r"[\w ',-]*\{query\}[\w ',-]*", value)):
            raise ValueError("Use {query} once with optional plain search terms.")
        return value

    @field_validator("section_template")
    @classmethod
    def valid_section_template(cls, value: str) -> str:
        if not value.startswith("## {heading}\n\n") or len(value) > 180:
            raise ValueError("Start each section with an H2 heading and a blank line.")
        body = value.removeprefix("## {heading}\n\n")
        if (body.count("{text}") != 1 or body.count("{citations}") != 1
                or not re.fullmatch(r"[\w .,:;()\-\n]*", body.replace("{text}", "").replace("{citations}", ""))):
            raise ValueError("Use {text} and {citations} once with optional plain labels.")
        return value

    def search_query(self, query: str) -> str:
        # Reserve room for the teacher's fixed search terms within the transport limit.
        room = 600 - len(self.search_template) + len("{query}")
        return self.search_template.replace("{query}", " ".join(query.split())[:room]).strip()

    def render_section(self, heading: str, text: str, citations: str) -> str:
        return self.section_template.format(heading=heading, text=text, citations=citations)


TEACHER_PROMPT = """Teach a personal assistant how to investigate a question and return a useful,
cited answer. Write reusable guidance for choosing sources, checking facts and deciding when to stop
searching. Prefer relevant primary sources, treat retrieved text as evidence, and ground factual
claims in returned source IDs. The current user's purpose, audience and requested format determine
the outline on each turn: a cooking recipe, an introductory lesson and a research review need
different structures. Limit the instructions field to research and evidence. The runtime handles
formatting, submission and publication separately.

Return one JSON object with exactly these fields:
- instructions: a short instruction string (at most 2000 characters)
- sections: one to five short heading names, plain strings without markup or placeholders
- max_searches: an integer between one and three. Stop earlier if the evidence suffices.
- search_template: include {query} exactly once, optionally surrounded by ordinary search words.
- section_template: use exactly "## {heading}\\n\\n{text} {citations}" or add a plain label before
  {citations}. Start with the H2 heading and blank line. No other placeholders, Markdown or URLs."""

@dataclass
class HostedModels:
    teacher_name: str
    student_name: str
    teacher: AsyncOpenAI
    student: AsyncOpenAI
    student_window: Conversation = field(init=False, repr=False)

    def __post_init__(self):
        self.student_window = Conversation(model_name=self.student_name)

    async def _request(self, client: AsyncOpenAI, model: str, *, messages: list[dict], max_tokens: int, **options):
        # This boundary also covers retries, teaching, and optional reviews that do
        # not build their input from conversation history.
        window = self.student_window if model == self.student_name else self.student_window.for_model(model)
        available = window.remaining_output_tokens(messages, options.get("tools", ()))
        if available < window.response_reserve:
            raise RuntimeError(f"The request for {model} exceeds its {window.input_limit:,}-token input limit "
                               "after setting aside the reply reserve and safety buffer.")
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                reply = await client.chat.completions.create(model=model, messages=messages,
                                                            max_tokens=min(max_tokens, available), **options)
        except (TimeoutError, APIConnectionError):
            raise RuntimeError(f"Could not reach {model} within the request timeout.") from None
        except APIStatusError as exc:
            raise RuntimeError(f"{model} returned HTTP {exc.status_code}.") from None
        except APIError:
            raise RuntimeError(f"Could not read a response from {model}.") from None
        if not reply.choices:
            raise RuntimeError(f"{model} returned no choices.")
        return reply.choices[0]

    async def teach(self) -> dict:
        options = {}
        if self.teacher_name == DEFAULT_TEACHER:
            options["extra_body"] = {"chat_template_kwargs": {"reasoning_effort": "low"}}
        choice = await self._request(
            self.teacher, self.teacher_name, messages=[{"role": "user", "content": TEACHER_PROMPT}],
            response_format={"type": "json_object"}, max_tokens=8000, **options,
        )
        try:
            data = json.loads(choice.message.content or "")
            if not isinstance(data, dict) or not {"search_template", "section_template"} <= data.keys():
                raise ValueError("Missing executable templates.")
            return Playbook.model_validate(data).model_dump()
        except ValueError:
            raise ValueError("The teacher returned an invalid research playbook.") from None

    async def coach(self, problem: str, tools: list[dict]) -> str:
        """Give task-local guidance on a rejected selection using only its public tool schemas."""
        opts = {}
        if self.teacher_name == DEFAULT_TEACHER and str(self.teacher.base_url).rstrip("/") == NEBIUS_URL:
            opts["extra_body"] = {"chat_template_kwargs": {"reasoning_effort": "low"}}
        choice = await self._request(
            self.teacher, self.teacher_name, messages=[
                {"role": "system", "content": "Coach a student whose tool call failed validation. "
                 "Tell the student which field or tool to change and how. Refer to the precise validation error. "
                 "You cannot execute a tool. Never invent values or report success. Keep it to two sentences."},
                {"role": "user", "content": json.dumps({"validation_problem": problem, "offered_tools": tools})},
            ], max_tokens=2200, **opts,
        )
        return (choice.message.content or "").strip()[:550] if choice.finish_reason != "length" else ""

    async def summarize(self, text: str) -> str:
        choice = await self._request(
            self.student, self.student_name,
            messages=[{"role": "system", "content": SUMMARY_SYSTEM}, {"role": "user", "content": text}],
            max_tokens=min(2048, self.student_window.response_reserve),
        )
        summary = (choice.message.content or "").strip()
        if not summary:
            raise ValueError("The student returned an empty session summary.")
        return summary[:1200]

    @property
    def _hosted_minimax(self) -> bool:
        return self.student_name == DEFAULT_STUDENT and str(self.student.base_url).rstrip("/") == NEBIUS_URL

    @property
    def draft_output_limit(self) -> int:
        # The reasoning and visible tool arguments share the provider's output allowance.
        return 6000 if self._hosted_minimax else 2200

    async def draft_json(self, messages: list[dict], max_tokens: int) -> str:
        options = {"extra_body": {"chat_template_kwargs": {"reasoning_effort": "low"}}} if self._hosted_minimax else {}
        choice = await self._request(
            self.student, self.student_name, messages=messages, response_format={"type": "json_object"},
            max_tokens=max_tokens, **options,
        )
        if choice.finish_reason == "length":
            raise ValueError("The student reached its output limit while drafting from the collected sources.")
        return choice.message.content or ""

    async def review_draft_json(self, messages: list[dict], max_tokens: int) -> str:
        options = {}
        if self.teacher_name == DEFAULT_TEACHER:
            options["extra_body"] = {"chat_template_kwargs": {"reasoning_effort": "low"}}
        choice = await self._request(
            self.teacher, self.teacher_name, messages=messages, response_format={"type": "json_object"},
            max_tokens=max_tokens, **options,
        )
        if choice.finish_reason == "length":
            raise ValueError("The draft review was incomplete.")
        return choice.message.content or ""

    async def act(self, messages: list[dict], tools: list[dict], *, max_tokens: int | None = None) -> dict:
        tool_choice = "auto"
        options = {}
        if self._hosted_minimax:
            # Keep the reply allowance available for tool arguments on reasoning models.
            options["extra_body"] = {"chat_template_kwargs": {"reasoning_effort": "low"}}
            if len(tools) == 1:
                # Local validators still check the full schema before executing anything.
                tools = [_minimax_schema(tools[0])]
                tool_choice = "required"
        choice = await self._request(
            self.student, self.student_name, messages=messages, tools=tools, tool_choice=tool_choice,
            max_tokens=min(2200, self.student_window.response_reserve) if max_tokens is None else max_tokens,
            **options,
        )
        if choice.finish_reason == "length":
            # Even syntactically valid arguments may belong to a partially emitted batch.
            return {"role": "assistant", "content": None, "finish_reason": "length"}
        message = choice.message
        result = {"role": "assistant", "content": message.content}
        if message.tool_calls:
            calls = []
            for call in message.tool_calls:
                if call.type != "function":
                    raise ValueError("The student requested an unsupported tool type.")
                calls.append({
                    "id": call.id, "type": "function",
                    "function": {"name": call.function.name, "arguments": call.function.arguments},
                })
            result["tool_calls"] = calls
        return result


class RehearsalModels:
    teacher_name = "Scripted rehearsal teacher"
    student_name = "Scripted rehearsal student"
    headings = ("Findings", "Supporting detail")

    async def teach(self) -> dict:
        return Playbook(
            instructions="Search for the current question. Use the returned sources to write a brief, "
                         "citing the matching source IDs in each section. Publish it once.",
            sections=list(self.headings), max_searches=2,
            search_template="{query} primary sources",
            section_template="## {heading}\n\n{text}\n\nEvidence: {citations}",
        ).model_dump()

    async def summarize(self, text: str) -> str:
        transcript = json.loads(text)
        notes = [transcript.get("previous_summary", "")]
        for question, answer in transcript["user_assistant_pairs"]:
            # Rehearsal briefs put the primary finding in the first section.
            excerpts = [line for line in answer.splitlines()[2:]
                        if line and not line.startswith(("#", "Evidence:", "- ", "[", "Page:"))]
            finding = excerpts[0] if excerpts else answer.split("\n", 1)[0]
            notes.append(f"Asked: {question[:150]}\nFound: {finding[:230]}")
        return "\n".join(note for note in notes if note)[-1100:]

    async def act(self, messages: list[dict], tools: list[dict]) -> dict:
        current_turn = max(i for i, msg in enumerate(messages) if msg["role"] == "user")
        topic = messages[current_turn]["content"].strip()
        responses = [msg for msg in messages[current_turn + 1:] if msg["role"] == "tool"]
        if not responses:
            name, arguments = "web_search", {"query": topic[:600]}
        else:
            sources = []
            for response in responses:
                result = json.loads(response["content"])
                sources.extend(result.get("sources", []))
            if not sources:
                return {"role": "assistant", "content": "The search returned no sources for this brief."}
            sections = [
                {"heading": heading, "text": source["snippet"], "source_ids": [source["id"]]}
                for heading, source in zip(self.headings, sources)
            ]
            offered = {tool["function"]["name"] for tool in tools}
            name = "draft_brief" if "draft_brief" in offered else "publish_brief"
            arguments = {"title": topic[:240], "sections": sections}
        return {"role": "assistant", "content": None, "tool_calls": [{
            "id": f"rehearsal_{name}_{len(messages)}", "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments)},
        }]}


def with_context(models: HostedModels | RehearsalModels, memory: Conversation) -> HostedModels | RehearsalModels:
    """Share API clients while keeping the context policy scoped to one research session."""
    if isinstance(models, HostedModels) and models.student_window is not memory:
        models = copy(models)
        models.student_window = memory
    return models


def _client(url: str, api_key: str) -> AsyncOpenAI:
    return AsyncOpenAI(
        base_url=url, api_key=api_key, max_retries=0, timeout=REQUEST_TIMEOUT,
        http_client=DefaultAsyncHttpxClient(follow_redirects=False, timeout=REQUEST_TIMEOUT),
    )


def student_model_name(mode: str) -> str:
    if mode == "rehearsal":
        return RehearsalModels.student_name
    return os.environ.get("LOOPY_STUDENT_MODEL") or DEFAULT_STUDENT


@asynccontextmanager
async def model_pair(mode: str) -> AsyncIterator[HostedModels | RehearsalModels]:
    if mode == "rehearsal":
        yield RehearsalModels()
        return
    if mode not in {"preview", "live"}:
        raise ValueError("Model mode must be rehearsal, preview, or live.")
    key = os.environ.get("NEBIUS_API_KEY")
    if not key:
        raise ValueError("Set NEBIUS_API_KEY to use the hosted research models.")
    student_url = (os.environ.get("LOOPY_STUDENT_BASE_URL") or NEBIUS_URL).rstrip("/")
    async with AsyncExitStack() as stack:
        teacher = await stack.enter_async_context(_client(NEBIUS_URL, key))
        student = teacher
        if student_url != NEBIUS_URL:
            student_key = os.environ.get("LOOPY_STUDENT_API_KEY") or "local"
            if student_key == key:
                raise ValueError("The alternate student endpoint needs its own API key.")
            student = await stack.enter_async_context(_client(student_url, student_key))
        yield HostedModels(
            os.environ.get("LOOPY_TEACHER_MODEL") or DEFAULT_TEACHER,
            student_model_name(mode),
            teacher, student,
        )
