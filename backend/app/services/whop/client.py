from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging_config import redact_secrets
from app.core.security import get_secret_store

logger = logging.getLogger("studio.whop.client")


class WhopAPIError(Exception):
    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False):
        super().__init__(redact_secrets(message))
        self.status_code = status_code
        self.retryable = retryable


def get_whop_token() -> str:
    store = get_secret_store()
    return store.get_secret("whop_api_token") or settings.whop_api_token or ""


def save_whop_token(token: str) -> None:
    store = get_secret_store()
    if token.strip():
        store.set_secret("whop_api_token", token.strip())
    else:
        store.delete_secret("whop_api_token")


class WhopClient:
    """Official Whop REST API v1 client for Bounties (Content Rewards) & Bounty Submissions."""

    def __init__(self, token: str | None = None, base_url: str | None = None, api_version_date: str | None = None):
        self.token = token if token is not None else get_whop_token()
        self.base_url = (base_url or settings.whop_api_base_url).rstrip("/")
        self.api_version_date = api_version_date or settings.whop_api_version_date

    def _headers(self) -> dict[str, str]:
        if not self.token:
            raise WhopAPIError("Whop User/API token is not configured.", status_code=401, retryable=False)
        return {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
            "Api-Version-Date": self.api_version_date,
        }

    def _request(self, method: str, path: str, params: dict[str, Any] | None = None, json_body: dict[str, Any] | None = None) -> Any:
        url = f"{self.base_url}{path}"
        try:
            resp = httpx.request(
                method,
                url,
                headers=self._headers(),
                params=params,
                json=json_body,
                timeout=25.0,
            )
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            raise WhopAPIError(f"Whop network error: {exc}", retryable=True) from exc

        if resp.status_code >= 400:
            retryable = resp.status_code in (429, 500, 502, 503, 504)
            raise WhopAPIError(
                f"Whop API HTTP {resp.status_code}: {resp.text[:300]}",
                status_code=resp.status_code,
                retryable=retryable,
            )
        if not resp.content:
            return {}
        return resp.json()

    def list_bounties(self, limit: int = 50) -> list[dict[str, Any]]:
        data = self._request("GET", "/bounties", params={"limit": limit})
        if isinstance(data, dict):
            return data.get("data", data.get("items", []))
        return data if isinstance(data, list) else []

    def get_bounty(self, bounty_id: str) -> dict[str, Any]:
        return self._request("GET", f"/bounties/{bounty_id}")

    def list_submissions(self, limit: int = 50) -> list[dict[str, Any]]:
        data = self._request("GET", "/bounty_submissions", params={"limit": limit})
        if isinstance(data, dict):
            return data.get("data", data.get("items", []))
        return data if isinstance(data, list) else []

    def create_submission_attempt(self, bounty_id: str) -> dict[str, Any]:
        return self._request("POST", "/bounty_submissions", json_body={"bounty_id": bounty_id})

    def submit_submission_deliverable(
        self,
        submission_id: str,
        youtube_url: str,
        caption: str = "",
    ) -> dict[str, Any]:
        payload = {
            "deliverable": {
                "caption": caption[:500] if caption else "",
                "urls": [youtube_url],
            }
        }
        return self._request("POST", f"/bounty_submissions/{submission_id}/submit", json_body=payload)

    def get_submission(self, submission_id: str) -> dict[str, Any]:
        return self._request("GET", f"/bounty_submissions/{submission_id}")
