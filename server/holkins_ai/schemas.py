import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class MessageInput(StrictModel):
    request_id: UUID
    expected_revision: int = Field(ge=0)
    text: str = Field(min_length=1, max_length=2000)
    kind: Literal["message", "start_ready", "start_help", "start_similar", "continue_dialogue"] = "message"


class DraftInput(StrictModel):
    expected_revision: int = Field(ge=0)
    description: str = Field(max_length=2500)


class PreviewInput(DraftInput):
    description: str = Field(min_length=5, max_length=2500)
    name: str = Field(default="", max_length=100)
    contact_type: Literal["telegram", "email", "phone", "max"]
    contact: str = Field(min_length=3, max_length=254)

    @field_validator("contact")
    @classmethod
    def clean_contact(cls, value, info):
        kind = info.data.get("contact_type")
        if any(ch in value for ch in "\r\n\x00"):
            raise ValueError("Контакт должен быть одной строкой")
        if kind == "telegram":
            value = re.sub(r"^https?://t\.me/", "@", value)
            if not re.fullmatch(r"@?[A-Za-z][A-Za-z0-9_]{4,31}", value):
                raise ValueError("Укажите Telegram username, например @username")
            value = "@" + value.lstrip("@")
        elif kind == "max":
            if not re.fullmatch(r"https://max\.ru/u/[A-Za-z0-9_-]+/?", value):
                raise ValueError("Укажите прямую ссылку на профиль MAX: https://max.ru/u/…")
        elif kind == "email" and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Проверьте адрес электронной почты")
        elif kind == "phone":
            if not re.fullmatch(r"[+\d ()-]+", value) or not 10 <= len(re.sub(r"\D", "", value)) <= 15:
                raise ValueError("Укажите телефон с кодом страны")
        return value


class SubmitInput(StrictModel):
    request_id: UUID
    preview_id: UUID
    confirmed: Literal[True]


class TaskFact(StrictModel):
    text: str = Field(min_length=1, max_length=400)
    source_message_ids: list[int] = Field(min_length=1, max_length=4)


class ClientTask(StrictModel):
    business: TaskFact | None = None
    request: TaskFact | None = None
    outcome: TaskFact | None = None
    constraints: list[TaskFact] = Field(default_factory=list, max_length=8)
    uncertainty: TaskFact | None = None


class TaskEvidence(StrictModel):
    message_id: int = Field(gt=0)
    quote: str = Field(min_length=1, max_length=400)


class TaskUpdate(StrictModel):
    field: Literal['business', 'request', 'outcome', 'constraints', 'uncertainty']
    operation: Literal['set', 'add', 'remove', 'clear']
    text: str = Field(max_length=400)
    evidence: list[TaskEvidence] = Field(min_length=1, max_length=4)


class ScalarTaskUpdate(TaskUpdate):
    field: Literal['business', 'request', 'outcome', 'uncertainty']
    operation: Literal['set', 'clear']


class ConstraintTaskUpdate(TaskUpdate):
    field: Literal['constraints']
    operation: Literal['add', 'remove', 'clear']


class ModelAnswer(StrictModel):
    description: str = Field(max_length=2500, description="Ready-to-send first-person client inquiry in Russian, starting with 'Добрый день!': rewrite confirmed needs from the whole conversation into clear prose, preserving corrections, uncertainty and constraints. Never copy raw messages or add unaccepted suggestions. Empty if no task or explicitly cleared. Preserve a manually edited draft verbatim.")
    clear_description: bool = Field(default=False, description="True only if the visitor explicitly requests clearing or cancelling the existing draft. Then description must be empty. Ordinary company questions do not clear a draft.")
    reply: str = Field(min_length=1, max_length=2000)
    action: Literal["answer", "clarify", "review"]
    source_ids: list[str] = Field(max_length=8)
    task_updates: list[ScalarTaskUpdate | ConstraintTaskUpdate] = Field(default_factory=list, max_length=10)
    pricing_offer_ids: list[str] = Field(default_factory=list, max_length=4)
