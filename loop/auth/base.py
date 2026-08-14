"""
Authentication base classes for LOOP API.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass
class TokenResponse:
    """OAuth 2.0 token response — exactly as documented by LOOP."""

    access_token: str
    token_type: str  # Always "Bearer" per LOOP docs
    expires_in: int  # Seconds from issuance
    refresh_token: str | None = None
    _issued_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc), repr=False)

    def is_expired(self, buffer_seconds: int = 60) -> bool:
        """Return True if token has expired or will expire within buffer_seconds."""
        elapsed = (datetime.now(timezone.utc) - self._issued_at).total_seconds()
        return elapsed >= (self.expires_in - buffer_seconds)

    @property
    def authorization_header(self) -> str:
        return f"Bearer {self.access_token}"


class BaseAuth(ABC):
    """Abstract authentication provider for LOOP APIs."""

    @abstractmethod
    async def get_token(self) -> TokenResponse:
        """Obtain a valid access token, refreshing if necessary."""
        ...

    @abstractmethod
    async def force_refresh(self) -> TokenResponse:
        """Force acquisition of a new token regardless of cache state."""
        ...
