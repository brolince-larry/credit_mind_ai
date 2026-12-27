"""The fact sheets and the Gemini call, without a database or a network."""
import io
import json
import urllib.error

import pytest

from creditmind.assistant import facts
from creditmind.assistant.providers import AssistantError, Gemini, Preview, load_assistant


def gemini(reply=None, error=None, seen=None):
    def open_url(request, timeout):
        if seen is not None:
            seen.append(request)
        if error:
            raise error
        return io.BytesIO(json.dumps(reply).encode())
    return Gemini("secret-key", open_url=open_url)


def reply(*parts, reason="STOP"):
    return {"candidates": [{"content": {"parts": list(parts)}, "finishReason": reason}]}


def test_gemini_request_and_answer():
    seen = []
    client = gemini(reply({"text": "thinking", "thought": True}, {"text": "Because."}), seen=seen)
    assert client.answer("Rules", "A fact", "Why?") == ("Because.", "gemini-3.8-flash")
    request = seen[0]
    assert "secret-key" not in request.full_url
    assert request.get_header("X-goog-api-key") == "secret-key"
    body = json.loads(request.data)
    assert "A fact" in body["systemInstruction"]["parts"][0]["text"]
    assert body["contents"][0]["parts"][0]["text"] == "Why?"


@pytest.mark.parametrize("client", [
    gemini({"promptFeedback": {"blockReason": "SAFETY"}}),
    gemini(reply({"text": "half"}, reason="SAFETY")),
    gemini(error=urllib.error.HTTPError("u", 429, "busy", {}, None)),
    gemini(error=urllib.error.URLError("down")),
])
def test_gemini_failures_give_no_answer(client):
    with pytest.raises(AssistantError):
        client.answer("Rules", "Facts", "Why?")


def test_a_busy_model_passes_to_the_next():
    asked = []

    def open_url(request, timeout):
        asked.append(request.full_url)
        if len(asked) == 1:
            raise urllib.error.HTTPError("u", 503, "busy", {}, None)
        return io.BytesIO(json.dumps(reply({"text": "Ok"})).encode())

    assert Gemini("k", open_url=open_url).answer("R", "F", "Q?") == ("Ok", "gemini-3.6-flash")


def test_a_wrong_key_is_not_retried():
    asked = []

    def open_url(request, timeout):
        asked.append(request)
        raise urllib.error.HTTPError("u", 403, "no", {}, None)

    with pytest.raises(AssistantError):
        Gemini("k", open_url=open_url).answer("R", "F", "Q?")
    assert len(asked) == 1


def test_switching_it_on():
    assert load_assistant({}) is None
    assert isinstance(load_assistant({"CREDITMIND_ASSISTANT": "preview"}), Preview)
    assert load_assistant({"CREDITMIND_ASSISTANT": "gemini", "GEMINI_API_KEY": "k"}).model == "gemini-3.8-flash"
    for bad in ({"CREDITMIND_ASSISTANT": "gemini"}, {"CREDITMIND_ASSISTANT": "claude"}):
        with pytest.raises(ValueError):
            load_assistant(bad)


def test_staff_facts_leave_out_people():
    record = {"application_id": 424242, "created_by": "larry", "consent_reference": "CONSENT-9",
              "decisions": [{"decision": "decline", "decided_by": "larry", "reason": "Amina told me..."}],
              "review_open": False,
              "result": {"model": {"probability_of_default": 0.31}, "warnings": ["secret warning"],
                         "checks": [{"status": "review", "message": "Loan amount to income: 6.00 (maximum 5)"}],
                         "explanation": {"increases_risk": [{"label": "Loan amount"}], "reduces_risk": []}}}
    sheet = facts.staff_facts(record)
    assert "declined" in sheet and "31.0%" in sheet and "Loan amount" in sheet
    for private in ("424242", "larry", "CONSENT-9", "Amina", "secret warning"):
        assert private not in sheet


def test_customer_hears_nothing_before_the_letter():
    assert "No decision letter" in facts.customer_facts(None, [], True)
    letter = {"outcome": "Your application was not approved.", "flagged": ["The loan amount is high."],
              "explanation": "Written by an officer", "contact": "desk", "review_days": 14}
    sheet = facts.customer_facts(letter, [], False)
    assert "not approved" in sheet and "The loan amount is high." in sheet and "not yet" in sheet
    assert "Written by an officer" not in sheet
