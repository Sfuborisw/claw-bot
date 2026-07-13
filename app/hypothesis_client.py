"""HTTP client for the Hypothesis Log API (read-only endpoints for Phase 3).

CLAW BOT talks to Hypothesis Log over HTTP, exactly like it talks to the
Claude API — the two projects stay fully decoupled, each with its own DB.
Hypothesis Log runs on its own port (default 8001).
"""
import logging

import httpx

from .config import settings

logger = logging.getLogger("claw.hypothesis")


class HypothesisClient:
    def __init__(self) -> None:
        self.base = settings.hypothesis_api_base.rstrip("/")

    async def _get(self, path: str, params: dict | None = None) -> object:
        url = f"{self.base}{path}"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            logger.error("Hypothesis API error %s: %s", path, exc)
            raise

    async def health(self) -> bool:
        try:
            await self._get("/health")
            return True
        except httpx.HTTPError:
            return False

    # --- Hypotheses ---
    async def list_hypotheses(self) -> list[dict]:
        data = await self._get("/hypotheses")
        return data if isinstance(data, list) else []

    async def get_hypothesis(self, hypothesis_id: int) -> dict:
        return await self._get(f"/hypotheses/{hypothesis_id}")

    async def create_hypothesis(self, payload: dict) -> dict:
        """POST a new hypothesis. Raises httpx.HTTPStatusError on 4xx/5xx
        so the caller can surface validation errors back to the user."""
        url = f"{self.base}/hypotheses"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()

    async def verify_hypothesis(self, hypothesis_id: int, payload: dict) -> dict:
        """POST /hypotheses/{id}/verify. Backend computes actual_direction,
        is_hit and price_change_pct from verification_price. Raises
        httpx.HTTPStatusError on 4xx/5xx so the caller can surface errors."""
        url = f"{self.base}/hypotheses/{hypothesis_id}/verify"
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(url, json=payload)
        resp.raise_for_status()
        return resp.json()

    # --- Signals ---
    async def list_signals(self) -> list[dict]:
        data = await self._get("/signals")
        return data if isinstance(data, list) else []

    # --- Analysis ---
    async def analysis_overall(self) -> dict:
        return await self._get("/analysis/overall")

    async def analysis_by_signal(self) -> list[dict]:
        data = await self._get("/analysis/by-signal")
        return data if isinstance(data, list) else []

    async def analysis_by_confidence(self) -> list[dict]:
        data = await self._get("/analysis/by-confidence")
        return data if isinstance(data, list) else []

    async def analysis_correlation(self) -> dict:
        return await self._get("/analysis/correlation")


hypothesis_client = HypothesisClient()
