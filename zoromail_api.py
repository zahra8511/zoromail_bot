"""
ZoroMail API client.

============================================================================
 IMPORTANT  -  ADJUST THE ENDPOINTS TO MATCH https://zoromail.com/docs.php
============================================================================
All HTTP details for ZoroMail are collected in the `Endpoints` block below.
Because the exact contract of docs.php may evolve, this client is written to
be tolerant: it accepts several common JSON shapes and normalises them into
the small dataclasses used by the bot (`Message`, `MessageDetail`).

If your docs.php differs, you usually only need to edit:
  * the path/params inside each method of `ZoroMailClient`, and
  * the `_parse_*` helpers that map the raw JSON to our dataclasses.
============================================================================
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import httpx

import config

log = logging.getLogger(__name__)

# Network timeouts (seconds)
_TIMEOUT = httpx.Timeout(20.0, connect=10.0)


class ZoroMailError(Exception):
    """Raised when the ZoroMail API returns an error or unexpected payload."""


@dataclass
class Message:
    """A single inbox item (summary)."""

    id: str
    sender: str
    subject: str
    date: str = ""
    seen: bool = False


@dataclass
class MessageDetail:
    """Full content of one message."""

    id: str
    sender: str
    subject: str
    date: str = ""
    body_text: str = ""
    body_html: str = ""
    attachments: list[str] = field(default_factory=list)


def _as_list(data: Any) -> list[dict]:
    """Pull a list of dicts out of the many shapes APIs like to return."""
    if data is None:
        return []
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    if isinstance(data, dict):
        for key in ("messages", "data", "result", "results", "items", "mails", "emails"):
            inner = data.get(key)
            if isinstance(inner, list):
                return [d for d in inner if isinstance(d, dict)]
        # a single object
        return [data]
    return []


def _pick(d: dict, *keys: str, default: str = "") -> str:
    for k in keys:
        if k in d and d[k] is not None:
            return str(d[k])
    return default


class ZoroMailClient:
    """Async client wrapping the ZoroMail HTTP API."""

    def __init__(self) -> None:
        self.base = config.API_BASE

    # -- low level ----------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if config.API_KEY and config.AUTH_MODE == "header":
            headers[config.AUTH_HEADER] = f"{config.AUTH_PREFIX}{config.API_KEY}"
        return headers

    def _params(self, params: dict | None = None) -> dict:
        params = dict(params or {})
        if config.API_KEY and config.AUTH_MODE == "query":
            params[config.AUTH_QUERY] = config.API_KEY
        return params

    async def _request(self, method: str, path: str, *, params: dict | None = None,
                       json: dict | None = None) -> Any:
        url = path if path.startswith("http") else f"{self.base}/{path.lstrip('/')}"
        try:
            async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True) as client:
                resp = await client.request(
                    method,
                    url,
                    params=self._params(params),
                    json=json,
                    headers=self._headers(),
                )
        except httpx.HTTPError as exc:  # network / DNS / timeout
            log.error("ZoroMail request failed: %s", exc)
            raise ZoroMailError(f"Tidak bisa menghubungi ZoroMail: {exc}") from exc

        if resp.status_code >= 400:
            log.error("ZoroMail %s %s -> %s: %s", method, url, resp.status_code, resp.text[:300])
            raise ZoroMailError(f"ZoroMail merespons {resp.status_code}.")

        # Some PHP APIs return text/plain JSON; try json then fall back.
        try:
            return resp.json()
        except ValueError:
            text = resp.text.strip()
            raise ZoroMailError(f"Respons bukan JSON: {text[:200]}")

    # -- high level ---------------------------------------------------------
    # ====================================================================
    #  Endpoints  -  EDIT HERE to match https://zoromail.com/docs.php
    # ====================================================================

    async def get_domains(self) -> list[str]:
        """Return the list of available domains (e.g. ['zoromail.com'])."""
        try:
            data = await self._request("GET", "/api/domains")
        except ZoroMailError:
            return []
        domains: list[str] = []
        if isinstance(data, list):
            for item in data:
                if isinstance(item, str):
                    domains.append(item.lstrip("@"))
                elif isinstance(item, dict):
                    domains.append(_pick(item, "domain", "name").lstrip("@"))
        elif isinstance(data, dict):
            for item in _as_list(data):
                domains.append(_pick(item, "domain", "name").lstrip("@"))
        return [d for d in domains if d]

    async def create_email(self, login: str | None = None,
                           domain: str | None = None) -> str:
        """Create / generate a temporary email address and return it."""
        params: dict[str, Any] = {}
        if login:
            params["login"] = login
        if domain or config.DEFAULT_DOMAIN:
            params["domain"] = domain or config.DEFAULT_DOMAIN

        data = await self._request("GET", "/api/create", params=params)

        # Accept {"email": "..."} / {"address": "..."} / plain string / nested.
        if isinstance(data, str) and "@" in data:
            return data.strip()
        if isinstance(data, dict):
            email = _pick(data, "email", "address", "mail", "login")
            if "@" not in email:
                inner = data.get("data") or data.get("result")
                if isinstance(inner, dict):
                    email = _pick(inner, "email", "address", "mail")
            if "@" in email:
                return email
        raise ZoroMailError("Tidak bisa membaca alamat email dari respons API.")

    async def get_messages(self, email: str) -> list[Message]:
        """List inbox messages for the given address."""
        data = await self._request("GET", "/api/messages", params={"email": email})
        return [self._parse_message(item) for item in _as_list(data)]

    async def get_message(self, email: str, message_id: str) -> MessageDetail:
        """Fetch the full content of one message."""
        data = await self._request(
            "GET", "/api/message", params={"email": email, "id": message_id}
        )
        if isinstance(data, dict):
            inner = data.get("data") or data.get("result") or data.get("message")
            if isinstance(inner, dict):
                data = inner
        return self._parse_detail(data, message_id)

    async def delete_email(self, email: str) -> bool:
        """Release / delete an address. Returns True on success (best effort)."""
        try:
            await self._request("GET", "/api/delete", params={"email": email})
            return True
        except ZoroMailError:
            return False

    # -- parsers ------------------------------------------------------------
    @staticmethod
    def _parse_message(d: dict) -> Message:
        return Message(
            id=_pick(d, "id", "uid", "message_id", "mail_id"),
            sender=_pick(d, "from", "sender", "from_email", "mail_from", default="(tanpa pengirim)"),
            subject=_pick(d, "subject", "title", "mail_subject", default="(tanpa subjek)"),
            date=_pick(d, "date", "created_at", "time", "receivedAt"),
            seen=bool(d.get("seen") or d.get("read") or False),
        )

    @staticmethod
    def _parse_detail(d: dict, fallback_id: str) -> MessageDetail:
        attachments: list[str] = []
        raw_att = d.get("attachments")
        if isinstance(raw_att, list):
            for a in raw_att:
                if isinstance(a, str):
                    attachments.append(a)
                elif isinstance(a, dict):
                    attachments.append(_pick(a, "filename", "name", "file"))
        return MessageDetail(
            id=_pick(d, "id", "uid", "message_id", default=fallback_id),
            sender=_pick(d, "from", "sender", "from_email", default="(tanpa pengirim)"),
            subject=_pick(d, "subject", "title", default="(tanpa subjek)"),
            date=_pick(d, "date", "created_at", "time", "receivedAt"),
            body_text=_pick(d, "body_text", "text", "body", "textBody", "message"),
            body_html=_pick(d, "body_html", "html", "htmlBody"),
            attachments=[a for a in attachments if a],
        )
