"""
Google Authentication module.

Architecture Decision:
- Strategy pattern: OAuth2 and Service Account are two strategies
- Credentials loaded from environment, never hardcoded
- Token refresh handled automatically by google-auth libraries
- Service Account preferred for server-to-server (Drive sync)
- OAuth2 available for user-impersonation scenarios
"""

import json
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from google.auth.credentials import Credentials
from google.auth.transport.requests import Request
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials as OAuth2Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from app.config.settings import Settings, get_settings
from app.utils.exceptions import AuthenticationError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

# Scopes required for Drive operations
SCOPES = [
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
]


class AuthStrategy(ABC):
    """Abstract base for Google authentication strategies."""

    @abstractmethod
    def get_credentials(self) -> Credentials:
        """Return valid Google credentials."""
        pass

    @abstractmethod
    def refresh_if_needed(self) -> None:
        """Refresh credentials if expired."""
        pass


class ServiceAccountAuth(AuthStrategy):
    """
    Service Account authentication for server-to-server interactions.

    Preferred for background sync jobs as it does not require user interaction.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._credentials: Credentials | None = None

    def get_credentials(self) -> Credentials:
        """Load service account credentials from JSON file."""
        if self._credentials is not None and self._credentials.valid:
            return self._credentials

        if not self._settings.google_service_account_file:
            raise AuthenticationError(
                "GOOGLE_SERVICE_ACCOUNT_FILE not configured in environment"
            )

        try:
            self._credentials = service_account.Credentials.from_service_account_file(
                str(self._settings.google_service_account_file),
                scopes=SCOPES,
            )
            logger.info("Service account credentials loaded successfully")
            return self._credentials
        except FileNotFoundError as e:
            raise AuthenticationError(
                f"Service account file not found: {self._settings.google_service_account_file}"
            ) from e
        except json.JSONDecodeError as e:
            raise AuthenticationError("Invalid JSON in service account file") from e

    def refresh_if_needed(self) -> None:
        """Service account credentials auto-refresh; no action needed."""
        pass


class OAuth2Auth(AuthStrategy):
    """
    OAuth2 authentication for user-impersonation scenarios.

    Requires user consent via browser. Token persisted to file.
    """

    TOKEN_FILE = Path("./credentials/oauth_token.json")

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._credentials: OAuth2Credentials | None = None

    def get_credentials(self) -> Credentials:
        """Load or refresh OAuth2 credentials."""
        if self._credentials is not None and self._credentials.valid:
            return self._credentials

        # Try loading existing token
        if self.TOKEN_FILE.exists():
            try:
                self._credentials = OAuth2Credentials.from_authorized_user_file(
                    str(self.TOKEN_FILE), SCOPES
                )
                logger.info("OAuth2 token loaded from file")
            except Exception as e:
                logger.warning(f"Failed to load existing token: {e}")
                self._credentials = None

        # Refresh if expired
        if self._credentials and self._credentials.expired and self._credentials.refresh_token:
            try:
                self._credentials.refresh(Request())
                self._save_token()
                logger.info("OAuth2 token refreshed")
            except Exception as e:
                logger.error(f"Failed to refresh token: {e}")
                self._credentials = None

        # Initiate new flow if no valid credentials
        if not self._credentials or not self._credentials.valid:
            self._credentials = self._initiate_flow()
            self._save_token()

        return self._credentials

    def _initiate_flow(self) -> OAuth2Credentials:
        """Initiate OAuth2 flow for user consent."""
        if not self._settings.google_client_id or not self._settings.google_client_secret:
            raise AuthenticationError(
                "GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET must be configured for OAuth2"
            )

        client_config = {
            "installed": {
                "client_id": self._settings.google_client_id,
                "client_secret": self._settings.google_client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [self._settings.google_redirect_uri],
            }
        }

        flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
        credentials = flow.run_local_server(port=0)
        logger.info("OAuth2 flow completed successfully")
        return credentials

    def _save_token(self) -> None:
        """Persist token to file for future use."""
        if self._credentials is None:
            return

        self.TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
        token_data = {
            "token": self._credentials.token,
            "refresh_token": self._credentials.refresh_token,
            "token_uri": self._credentials.token_uri,
            "client_id": self._credentials.client_id,
            "client_secret": self._credentials.client_secret,
            "scopes": self._credentials.scopes,
        }
        with open(self.TOKEN_FILE, "w") as f:
            json.dump(token_data, f)
        logger.info("OAuth2 token saved to file")

    def refresh_if_needed(self) -> None:
        """Refresh credentials if expired."""
        if self._credentials and self._credentials.expired and self._credentials.refresh_token:
            self._credentials.refresh(Request())
            self._save_token()


class GoogleAuthManager:
    """
    Manager that selects the appropriate authentication strategy.

    Defaults to Service Account for headless/server use.
    Falls back to OAuth2 if service account is not configured.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._strategy: AuthStrategy | None = None

    def get_auth(self) -> AuthStrategy:
        """
        Get the best available authentication strategy.

        Priority:
        1. Service Account (preferred for servers)
        2. OAuth2 (fallback for user impersonation)
        """
        if self._strategy is not None:
            return self._strategy

        # Try service account first
        if (
            self._settings.google_service_account_file
            and self._settings.google_service_account_file.exists()
        ):
            self._strategy = ServiceAccountAuth(self._settings)
            logger.info("Using Service Account authentication")
            return self._strategy

        # Fall back to OAuth2
        if self._settings.google_client_id and self._settings.google_client_secret:
            self._strategy = OAuth2Auth(self._settings)
            logger.info("Using OAuth2 authentication")
            return self._strategy

        raise AuthenticationError(
            "No Google authentication configured. "
            "Set GOOGLE_SERVICE_ACCOUNT_FILE or GOOGLE_CLIENT_ID/GOOGLE_CLIENT_SECRET"
        )

    def get_credentials(self) -> Credentials:
        """Convenience method to get credentials directly."""
        return self.get_auth().get_credentials()
