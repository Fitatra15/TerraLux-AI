"""
TerraLux AI — CDSE OAuth2 Client Credentials Authentication (Mission 1.1-C)

Uses the official Copernicus Data Space Ecosystem identity provider:
  POST https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token
  grant_type=client_credentials

Security guarantees:
- Reads credentials exclusively from configuration / environment variables.
- Never logs, prints, serializes, or includes client_secret or access_token in errors.
- Caches tokens in memory and refreshes proactively before expiration (60s margin).
- Bounds retries on HTTP 429 / 5xx; never retries bad credentials (401/403).
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Optional

import httpx

from app.config import settings

logger = logging.getLogger("terralux.eo.cdse_auth")

TOKEN_REFRESH_MARGIN_SECONDS = 60.0


class CdseError(RuntimeError):
    """Base error for Copernicus Data Space Ecosystem operations."""

    error_code: str = "cdse_error"
    http_status: int = 502


class CdseNotConfiguredError(CdseError):
    """Raised when CDSE_CLIENT_ID / CDSE_CLIENT_SECRET are not configured."""

    error_code = "cdse_not_configured"
    http_status = 503


class CdseAuthError(CdseError):
    """Raised on OAuth2 authentication failures (invalid credentials, rejected token)."""

    error_code = "cdse_auth_failed"
    http_status = 502


class CdseRateLimitError(CdseError):
    """Raised when CDSE responds with HTTP 429 after bounded retries."""

    error_code = "cdse_rate_limited"
    http_status = 429


class CdseTimeoutError(CdseError):
    """Raised when CDSE requests time out."""

    error_code = "cdse_timeout"
    http_status = 504


class CdseUpstreamError(CdseError):
    """Raised on unexpected CDSE upstream errors or malformed payloads."""

    error_code = "cdse_upstream_error"
    http_status = 502


def is_cdse_configured(
    client_id: Optional[str] = None,
    client_secret: Optional[str] = None,
) -> bool:
    """Returns True only when both CDSE OAuth2 client ID and secret are non-empty."""
    cid = (client_id if client_id is not None else settings.CDSE_CLIENT_ID) or ""
    csec = (client_secret if client_secret is not None else settings.CDSE_CLIENT_SECRET) or ""
    return bool(cid.strip() and csec.strip())


class CdseAuthClient:
    """Thread-safe OAuth2 client-credentials token manager for CDSE."""

    def __init__(
        self,
        *,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        token_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
        http_client: Optional[httpx.Client] = None,
        clock=time.monotonic,
    ) -> None:
        self._client_id = (client_id if client_id is not None else settings.CDSE_CLIENT_ID) or ""
        self._client_secret = (
            client_secret if client_secret is not None else settings.CDSE_CLIENT_SECRET
        ) or ""
        self.token_url = token_url or settings.CDSE_TOKEN_URL
        self.timeout_seconds = (
            float(timeout_seconds) if timeout_seconds is not None else float(settings.CDSE_TIMEOUT_SECONDS)
        )
        self.max_retries = (
            int(max_retries) if max_retries is not None else int(settings.CDSE_MAX_RETRIES)
        )
        self._http_client = http_client
        self._clock = clock

        self._lock = threading.Lock()
        self._cached_token: Optional[str] = None
        self._expires_at_mono: float = 0.0

    @property
    def configured(self) -> bool:
        return bool(self._client_id.strip() and self._client_secret.strip())

    def invalidate(self) -> None:
        """Clears the cached access token (e.g., after an upstream HTTP 401)."""
        with self._lock:
            self._cached_token = None
            self._expires_at_mono = 0.0

    def get_access_token(self, *, force_refresh: bool = False) -> str:
        """Returns a valid bearer token, refreshing when expired or missing."""
        if not self.configured:
            raise CdseNotConfiguredError(
                "CDSE_CLIENT_ID and CDSE_CLIENT_SECRET are not configured on this server."
            )

        with self._lock:
            now = self._clock()
            if (
                not force_refresh
                and self._cached_token
                and now < (self._expires_at_mono - TOKEN_REFRESH_MARGIN_SECONDS)
            ):
                return self._cached_token

            token, expires_in = self._fetch_token_locked()
            self._cached_token = token
            self._expires_at_mono = self._clock() + max(1.0, expires_in)
            return token

    def _fetch_token_locked(self) -> tuple[str, float]:
        payload = {
            "grant_type": "client_credentials",
            "client_id": self._client_id.strip(),
            "client_secret": self._client_secret.strip(),
        }
        headers = {"Content-Type": "application/x-www-form-urlencoded"}

        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                if self._http_client is not None:
                    resp = self._http_client.post(
                        self.token_url,
                        data=payload,
                        headers=headers,
                        timeout=self.timeout_seconds,
                    )
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        resp = client.post(self.token_url, data=payload, headers=headers)
            except httpx.TimeoutException as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 ** attempt, 4.0) * 0.25)
                    continue
                raise CdseTimeoutError("CDSE OAuth2 token request timed out.") from None
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt < self.max_retries:
                    time.sleep(min(2.0 ** attempt, 4.0) * 0.25)
                    continue
                logger.warning("CDSE token transport error: %s", type(exc).__name__)
                raise CdseUpstreamError("Unable to reach CDSE OAuth2 token endpoint.") from None

            if resp.status_code == 200:
                try:
                    data = resp.json()
                except Exception:
                    raise CdseUpstreamError("CDSE OAuth2 token response was not valid JSON.") from None
                token = data.get("access_token")
                if not token or not isinstance(token, str):
                    raise CdseUpstreamError("CDSE OAuth2 token response missing access_token.")
                raw_exp = data.get("expires_in", 600)
                try:
                    expires_in = float(raw_exp)
                except (TypeError, ValueError):
                    expires_in = 600.0
                return token, expires_in

            if resp.status_code in (400, 401, 403):
                # Never echo upstream body that could contain sensitive hints
                raise CdseAuthError(
                    f"CDSE OAuth2 authentication rejected (HTTP {resp.status_code}). Verify configured credentials."
                )

            if resp.status_code == 429:
                if attempt < self.max_retries:
                    retry_after = resp.headers.get("Retry-After")
                    try:
                        delay = min(float(retry_after), 5.0) if retry_after else 0.5 * (2 ** attempt)
                    except ValueError:
                        delay = 0.5 * (2 ** attempt)
                    time.sleep(delay)
                    continue
                raise CdseRateLimitError("CDSE OAuth2 token endpoint rate limit exceeded (HTTP 429).")

            if 500 <= resp.status_code < 600 and attempt < self.max_retries:
                time.sleep(0.5 * (2 ** attempt))
                continue

            raise CdseUpstreamError(f"CDSE OAuth2 token request failed with HTTP {resp.status_code}.")

        raise CdseUpstreamError(f"CDSE OAuth2 authentication failed after retries: {type(last_err).__name__}")
