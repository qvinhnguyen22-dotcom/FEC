# -*- coding: utf-8 -*-
"""
Application Configuration Settings.
Loads configuration from environment variables with safe defaults.
"""

import os
from typing import List
from pydantic import BaseModel, Field

class Settings(BaseModel):
    PROJECT_NAME: str = os.getenv("PROJECT_NAME", "FLOOD ECONOMIC COMMANDER (FEC 2.1)")
    VERSION: str = os.getenv("VERSION", "2.1.0-MVP")
    PROJECT_VERSION: str = os.getenv("VERSION", "2.1.0-MVP")
    API_V1_PREFIX: str = os.getenv("API_V1_PREFIX", "/api/v1")
    API_V1_STR: str = os.getenv("API_V1_PREFIX", "/api/v1")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "demo")
    
    # Security & Auth
    SECRET_KEY: str = os.getenv(
        "SECRET_KEY", 
        "fec_super_secret_jwt_signing_key_2026_hcmute_ai_in_economics"
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24)))
    
    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'fec_local.db')}"
    )
    
    # CORS
    CORS_ORIGINS: List[str] = ["*"]
    
    # Default Pagination
    DEFAULT_PAGE_SIZE: int = 20
    MAX_PAGE_SIZE: int = 100

settings = Settings()
