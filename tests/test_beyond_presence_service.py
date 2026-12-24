import asyncio
from types import SimpleNamespace

from app.services.beyond_presence_service import BeyondPresenceService


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self.payload = payload or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError("HTTP error")

    def json(self):
        return self.payload


class FakeClient:
    def __init__(self, **kwargs):
        self.requests = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return None

    async def get(self, url, headers):
        self.requests.append((url, headers))
        if url.endswith("/auth/verify"):
            return FakeResponse(204)
        return FakeResponse(200, {"data": [{"id": "agent-123"}]})


def test_status_verifies_key_and_agent(monkeypatch):
    client = FakeClient()
    monkeypatch.setattr(
        "app.services.beyond_presence_service.httpx.AsyncClient",
        lambda **kwargs: client,
    )
    service = BeyondPresenceService()
    service.settings = SimpleNamespace(bey_api_key="not-logged", bey_agent_id="agent-123")

    result = asyncio.run(service.status())

    assert result["available"] is True
    assert client.requests[0][1] == {"x-api-key": "not-logged"}


def test_status_requires_agent_configuration():
    service = BeyondPresenceService()
    service.settings = SimpleNamespace(bey_api_key="configured", bey_agent_id="")

    result = asyncio.run(service.status())

    assert result["available"] is False
    assert "BEY_AGENT_ID" in result["message"]


def test_embed_url_does_not_expose_api_key(monkeypatch):
    service = BeyondPresenceService()
    service.settings = SimpleNamespace(bey_agent_id="agent-123")

    async def ready_status():
        return {"available": True, "message": "Ready"}

    monkeypatch.setattr(service, "status", ready_status)
    result = asyncio.run(service.embed_config())

    assert result["url"] == "https://bey.chat/agent-123"
    assert "api-key" not in result["url"]
