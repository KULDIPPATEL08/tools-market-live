import os
from typing import Literal
from urllib.parse import urlsplit
from pydantic import model_validator
from typing import List
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    PROJECT_NAME: str = "Tools Market Live"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    PORT: int = 8000
    HOST: str = "127.0.0.1"
    DEBUG: bool = False
    APP_ENV: Literal["development", "production"] = "development"
    PUBLIC_ORIGIN: str = ""
    OWNER_PASSWORD_HASH: str = ""
    WORKSPACE_ACCOUNTS: dict[str, str] = {}
    REDIS_URL: str = ""
    QUEUE_NAME: str = "scoutboard"
    RERANKER_PATH: str = ""

    @model_validator(mode="after")
    def validate_deployment(self):
        if self.APP_ENV == "production":
            origin = urlsplit(self.PUBLIC_ORIGIN)
            if (origin.scheme != "https" or not origin.hostname or origin.username or
                    self.PUBLIC_ORIGIN != f"https://{origin.netloc}" or self.DEBUG or self.ALLOW_PRIVATE_IPS):
                raise ValueError("Set an exact HTTPS PUBLIC_ORIGIN, disable debug and private connectors")
            import re
            if not re.fullmatch(r"\$2[aby]\$(12|13|14)\$[./A-Za-z0-9]{53}", self.OWNER_PASSWORD_HASH):
                raise ValueError("Configure OWNER_PASSWORD_HASH (bcrypt cost 12–14)")
            if self.WORKSPACE_ACCOUNTS and not self.DATABASE_URL.startswith(("postgresql://", "postgresql+psycopg://")):
                raise ValueError("Additional accounts require PostgreSQL")
            for name, encoded in self.WORKSPACE_ACCOUNTS.items():
                if name == "owner" or not re.fullmatch(r"[a-z][a-z0-9_]{1,30}", name):
                    raise ValueError("Invalid workspace name")
                if not re.fullmatch(r"\$2[aby]\$(12|13|14)\$[./A-Za-z0-9]{53}", encoded):
                    raise ValueError("Each account requires a bcrypt hash")
        elif self.WORKSPACE_ACCOUNTS:
            raise ValueError("Workspace accounts require production mode")
        return self
    
    # Database
    DATABASE_URL: str = "sqlite:///./scoutboard.db"
    
    # Security
    SECRET_KEY: str = os.urandom(32).hex()
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173,http://127.0.0.1:3000"
    
    # SSRF Protection
    ALLOW_PRIVATE_IPS: bool = False
    REQUEST_TIMEOUT_SECONDS: int = 15
    MAX_CONTENT_LENGTH_BYTES: int = 5 * 1024 * 1024  # 5MB
    
    # AI Assistant configuration
    AI_PROVIDER: str = "local"  # local, ollama, openai_compatible
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3"
    OPENAI_COMPATIBLE_API_KEY: str = ""
    OPENAI_COMPATIBLE_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_COMPATIBLE_MODEL: str = "gpt-4o-mini"
    
    # Connectors
    GITHUB_API_TOKEN: str = ""
    
    # Universal Search Providers (Free-first by default)
    SEARCH_PROVIDER: str = "auto"  # auto, duckduckgo, brave, tavily, local
    BRAVE_API_KEY: str = ""
    TAVILY_API_KEY: str = ""
    
    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    class Config:
        env_file = ".env"
        extra = "allow"
        hide_input_in_errors = True

settings = Settings()

