# -*- coding: utf-8 -*-
"""
Application Configuration Settings.
Loads configuration from environment variables with safe defaults.
"""

import os
import secrets
import sys
from typing import List
from pydantic import BaseModel, Field

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_FORBIDDEN_WEAK_SECRETS = {
    "",
    "secret",
    "changeme",
    "fec_super_secret_jwt_signing_key_2026_hcmute_ai_in_economics",
}


def _resolve_jwt_secret_key() -> str:
    """Resolve JWT signing key from environment without any hardcoded fallback secret."""
    env_mode = os.getenv("ENVIRONMENT", "demo").strip().lower()
    raw_secret = (os.getenv("SECRET_KEY") or "").strip()
    if raw_secret and raw_secret not in _FORBIDDEN_WEAK_SECRETS and len(raw_secret) >= 24:
        return raw_secret
    if env_mode == "production":
        raise RuntimeError(
            "CRITICAL SECURITY ERROR: Strong SECRET_KEY (>=24 chars) must be set via environment variable in production!"
        )
    # Ephemeral CSPRNG key generated per runtime process (never hardcoded in source code)
    generated = secrets.token_urlsafe(48)
    os.environ["SECRET_KEY"] = generated
    return generated


def load_local_dotenv(dotenv_path: str = None) -> None:
    """Load key=value pairs from local .env file without overriding existing OS environment variables."""
    if dotenv_path is None and (os.getenv("PYTEST_CURRENT_TEST") or "pytest" in sys.modules):
        return
    path = dotenv_path or os.path.join(PROJECT_ROOT, ".env")
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and val and key not in os.environ:
                    os.environ[key] = val
    except Exception:
        pass


# Automatically load local .env (gitignored) on startup
load_local_dotenv()

class Settings(BaseModel):
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "FLOOD ECONOMIC COMMANDER (FEC 2.1)")
    VERSION: str = os.getenv("VERSION", "2.1.0-MVP")
    PROJECT_VERSION: str = os.getenv("VERSION", "2.1.0-MVP")
    API_V1_PREFIX: str = os.getenv("API_V1_PREFIX", "/api/v1")
    API_V1_STR: str = os.getenv("API_V1_PREFIX", "/api/v1")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "demo")
    PROJECT_ROOT: str = PROJECT_ROOT
    
    # Storage & Uploads
    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", os.path.join(PROJECT_ROOT, "storage", "uploads"))
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "25"))
    ALLOWED_EXTENSIONS: List[str] = [".xlsx", ".xls", ".csv"]
    
    # Security & Auth (Zero hardcoded secrets — loaded from env or ephemeral CSPRNG)
    SECRET_KEY: str = Field(default_factory=_resolve_jwt_secret_key)
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24)))
    
    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(PROJECT_ROOT, 'fec_local.db')}"
    )
    
    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    
    # Default Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

settings = Settings()
