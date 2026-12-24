import json
import httpx
from app.core.config import get_settings


class GroqService:
    def __init__(self):
        self.settings = get_settings()
        self.configured = bool(self.settings.groq_api_key)

    async def _json_completion(self, system: str, user: str, retries: int = 1) -> dict:
        if not self.configured:
            raise RuntimeError("Groq is not configured")
        payload = {
            "model": self.settings.groq_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
        }
        last_error = None
        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=20.0) as client:
                    response = await client.post(
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={"Authorization": f"Bearer {self.settings.groq_api_key}"},
                        json=payload,
                    )
                if response.status_code == 401 or response.status_code == 403:
                    raise RuntimeError("Groq rejected the configured API key.")
                if response.status_code == 402:
                    raise RuntimeError("Groq account usage limit reached. Check the account quota before retrying.")
                if response.status_code == 429:
                    raise RuntimeError("Groq rate limit reached. Wait before retrying.")
                if response.status_code == 400 or response.status_code == 413:
                    raise RuntimeError(
                        f"Groq rejected the analysis request (HTTP {response.status_code}). "
                        "Check the model and resume size."
                    )
                if response.status_code >= 500:
                    raise RuntimeError(
                        f"Groq is temporarily unavailable (HTTP {response.status_code}). Please retry later."
                    )
                if response.status_code >= 400:
                    raise RuntimeError(f"Groq rejected the request (HTTP {response.status_code}).")
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                return json.loads(content)
            except RuntimeError:
                raise
            except (httpx.HTTPError, json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
                last_error = exc
        if isinstance(last_error, (json.JSONDecodeError, KeyError, IndexError, TypeError)):
            raise RuntimeError("Groq returned an invalid structured response after retrying.") from last_error
        raise RuntimeError("Could not reach Groq after retrying. Check the network and retry later.") from last_error
