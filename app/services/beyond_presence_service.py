from urllib.parse import quote

import httpx

from app.core.config import get_settings


class BeyondPresenceService:
    API_BASE_URL = "https://api.bey.dev/v1"
    CHAT_BASE_URL = "https://bey.chat"

    def __init__(self):
        self.settings = get_settings()

    async def status(self) -> dict:
        if not self.settings.bey_api_key or not self.settings.bey_agent_id:
            return {
                "available": False,
                "message": "Set BEY_API_KEY and BEY_AGENT_ID in .env to enable video.",
            }
        headers = {"x-api-key": self.settings.bey_api_key}
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                verification = await client.get(f"{self.API_BASE_URL}/auth/verify", headers=headers)
                if verification.status_code != 204:
                    return {"available": False, "message": "Beyond Presence rejected the configured API key."}
                response = await client.get(f"{self.API_BASE_URL}/agents?limit=50", headers=headers)
                response.raise_for_status()
            payload = response.json()
            if isinstance(payload, list):
                agents = payload
            elif isinstance(payload, dict):
                agents = payload.get("data", payload.get("items", payload.get("agents", [])))
            else:
                agents = []
            if isinstance(agents, dict):
                agents = agents.get("items", [])
            if not isinstance(agents, list):
                agents = []
            if not any(
                isinstance(agent, dict) and agent.get("id") == self.settings.bey_agent_id
                for agent in agents
            ):
                return {
                    "available": False,
                    "message": "The configured agent ID was not found in this Beyond Presence account.",
                }
            return {
                "available": True,
                "message": "Beyond Presence video interviewer is ready.",
            }
        except httpx.HTTPError:
            return {
                "available": False,
                "message": "Could not verify Beyond Presence right now. Text mode is still available.",
            }

    async def embed_config(self) -> dict:
        provider_status = await self.status()
        if not provider_status["available"]:
            return provider_status
        agent_id = quote(self.settings.bey_agent_id, safe="")
        return {
            "available": True,
            "message": provider_status["message"],
            "url": f"{self.CHAT_BASE_URL}/{agent_id}",
        }
