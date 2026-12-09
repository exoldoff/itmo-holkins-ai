"""Routing/state regressions; wording quality is evaluated with real-model cases."""
from uuid import uuid4

import pytest

from holkins_ai.app import API
from holkins_ai.providers import ProviderFailure
from test_assistant import client, settings, send, preview


@pytest.mark.parametrize("kind", ["start_ready", "start_similar"])
def test_ready_company_question_is_not_copied_into_request(client, kind):
    send(client, "Начать", kind)
    state = send(client, "Кто основатель Holkins?").json()["state"]
    assert len(client.app.state.provider.calls) == 1
    assert state["description"] == ""
    assert not state["offer_available"]


@pytest.mark.parametrize("available", [False, True])
def test_ready_failure_keeps_previous_draft_and_does_not_claim_completion(client, available):
    client.app.state.provider.answer.update(description="Добрый день! Нужна помощь магазину.")
    previous = send(client, "Нужна помощь магазину").json()["state"]
    send(client, "Знаю, что мне нужно", "start_ready")
    if available:
        client.app.state.provider.failure = ProviderFailure("network_unknown")
    else:
        client.app.state.provider = None
    result = send(client, "вообще хочу другое, еще подумаю").json()
    assert result["code"] in ("network_unknown", "model_unavailable")
    assert result["state"]["description"] == previous["description"]
    assert not result["state"]["offer_available"]
    assert "не получается" in result["state"]["messages"][-1]["text"]
    # The ordinary request form remains usable without generation.
    assert preview(client, "Моя вручную составленная задача")["payload"]["description"] == "Моя вручную составленная задача"


def test_ready_retry_generates_once_and_keeps_manual_draft(client):
    send(client, "Знаю, что мне нужно", "start_ready")
    state = client.get(API + "/session").json()["state"]
    manual = "Мой текст без приветствия. Сохранить дословно."
    state = client.patch(API + "/draft", json={"expected_revision": state["revision"], "description": manual}).json()["state"]
    client.app.state.provider.answer.update(description="Добрый день! Другой текст модели.", action="review")
    body = {"request_id": str(uuid4()), "expected_revision": state["revision"], "text": "Составь заявку"}
    first = client.post(API + "/messages", json=body)
    assert first.status_code == 200
    assert first.json()["state"]["description"] == manual
    assert client.post(API + "/messages", json=body).json() == first.json()
    assert len(client.app.state.provider.calls) == 1
