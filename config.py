import os
from typing import List, Optional
from pydantic import validator
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load .env file if it exists
load_dotenv()

class Settings(BaseSettings):
    """Application settings configured via environment variables"""
    
    # OpenAI Configuration (legacy, kept for optional fallback)
    OPENAI_API_KEY: Optional[str] = "uigyjrxcgijolk"

    # Groq Configuration
    GROQ_API_KEY: Optional[str] = None
    GROQ_MODEL: str = "groq/compound-mini"

    # Gemini Configuration (read from local .env)
    GOOGLE_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"

    # NVIDIA NIM Configuration (OpenAI-compatible)
    NVIDIA_API_KEY: Optional[str] = None
    NVIDIA_MODEL: str = "nvidia/nemotron-3.5-lightning-30b-a3b"
    NVIDIA_API_BASE: str = "https://integrate.api.nvidia.com/v1"

    # LLM Configuration
    LLM_PROVIDER: str = "ollama"  # Options: "openai", "ollama", "groq", "gemini", "nvidia"

    # Ollama Configuration
    OLLAMA_API_BASE: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "mistral"
    OLLAMA_SUMMARIZATION_MODEL: str = "mistral"
    OLLAMA_MULTILINGUAL_MODEL: str = "mistral"
    OLLAMA_FALLBACK_MODEL: str = "mistral"

    # Ollama Settings
    OLLAMA_USE_STRUCTURED_OUTPUT: bool = True
    OLLAMA_TEMPERATURE: float = 0.1  # Lower for more consistent JSON
    OLLAMA_MAX_RETRIES: int = 3

    # Summarization pipeline
    ENABLE_REFINEMENT_LOOP: bool = True  # NLI critique + refinement referee agents

    # Audio Processing & Tier Restrictions
    HUGGINGFACE_TOKEN: Optional[str] = None
    DIARIZATION_MODEL_PATH: str = "./models/speaker-diarization-3.1"
    
    # Testing: Disable all free-trial, size & duration limits
    DISABLE_TIER_LIMITS: bool = True

    # Audio Tier Restrictions (unbounded for full testing)
    FREE_TIER_MAX_DURATION_SEC: int = 864000    # 240 hours
    FREE_TIER_MAX_SIZE_MB: int = 10240          # 10 GB
    PREMIUM_TIER_MAX_DURATION_SEC: int = 864000 # 240 hours
    PREMIUM_TIER_MAX_SIZE_MB: int = 10240       # 10 GB

    @property
    def PREMIERE_TIER_MAX_DURATION_SEC(self):
        return self.PREMIUM_TIER_MAX_DURATION_SEC

    @property
    def PREMIERE_TIER_MAX_SIZE_MB(self):
        return self.PREMIUM_TIER_MAX_SIZE_MB

    # Storage
    STORAGE_DIR: str = "job_results"

    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    LOG_LEVEL: str = "info"
    WORKERS: int = 1

    # Security
    ENABLE_HTTPS: bool = False
    SSL_CERT_PATH: Optional[str] = None
    SSL_KEY_PATH: Optional[str] = None

    # CORS
    CORS_ORIGINS: str = "*"

    @validator("CORS_ORIGINS")
    def parse_cors_origins(cls, v):
        if v == "*":
            return ["*"]
        return [i.strip() for i in v.split(",") if i.strip()]

    @validator("LLM_PROVIDER")
    def validate_llm_provider(cls, v, values):
        if v not in ["openai", "ollama", "groq", "gemini", "nvidia"]:
            raise ValueError(f"LLM_PROVIDER must be 'openai', 'ollama', 'groq', 'gemini', or 'nvidia', got {v}")

        # If using OpenAI, validate API key
        if v == "openai" and not values.get("OPENAI_API_KEY"):
            raise ValueError(
                "OPENAI_API_KEY environment variable is required when LLM_PROVIDER is 'openai'"
            )

        # If using Groq, validate API key
        if v == "groq" and not values.get("GROQ_API_KEY"):
            raise ValueError(
                "GROQ_API_KEY environment variable is required when LLM_PROVIDER is 'groq'"
            )

        # If using NVIDIA NIM, validate API key
        if v == "nvidia" and not values.get("NVIDIA_API_KEY"):
            raise ValueError(
                "NVIDIA_API_KEY environment variable is required when LLM_PROVIDER is 'nvidia'"
            )

        return v

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # Silently ignore unrecognised env vars

# Initialize settings
settings = Settings()

# Ensure storage directory exists
os.makedirs(settings.STORAGE_DIR, exist_ok=True)

# Set OpenAI API key in environment if using OpenAI
if settings.LLM_PROVIDER == "openai" and settings.OPENAI_API_KEY:
    os.environ["OPENAI_API_KEY"] = settings.OPENAI_API_KEY

def get_settings():
    """Function to get settings (can be used as dependency in FastAPI)"""
    return settings
