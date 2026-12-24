import asyncio
from types import SimpleNamespace

import pytest

from app.services.groq_service import GroqService


class FakeResponse:
    def __init__(self, status_code):
        self.status_code = status_code

    def raise_for_status(self):
        raise AssertionError("Unexpected status passed to raise_for_status")


class FakeClient:
    def __init__(self, status_code):
        self.status_code = status_code

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def post(self, *args, **kwargs):
        return FakeResponse(self.status_code)


@pytest.mark.parametrize(
    ("status_code", "message"),
    [
        (401, "Groq rejected the configured API key."),
        (402, "Groq account usage limit reached. Check the account quota before retrying."),
        (429, "Groq rate limit reached. Wait before retrying."),
    ],
)
def test_groq_provider_errors_are_specific(monkeypatch, status_code, message):
    monkeypatch.setattr(
        "app.services.groq_service.httpx.AsyncClient",
        lambda **kwargs: FakeClient(status_code),
    )
    service = GroqService()
    service.settings = SimpleNamespace(
        groq_api_key="not-logged",
        groq_model="test-model",
    )
    service.configured = True

    with pytest.raises(RuntimeError, match=message):
        asyncio.run(service._json_completion("system", "user"))
