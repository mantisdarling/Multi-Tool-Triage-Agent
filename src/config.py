"""Configuration module for environment loading and credential validation."""

import os
from dotenv import load_dotenv

load_dotenv()

PLACEHOLDER_KEY = "your_api_key_here"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def get_gemini_api_key():
    """Retrieve and validate the Gemini API key from environment variables.

    Loads environment configuration through python_dotenv, strips surrounding
    whitespace, rejects empty or placeholder values, and raises a sanitized
    RuntimeError without exposing credential contents.
    """
    raw_key = os.getenv("GEMINI_API_KEY")
    if raw_key is None:
        raise RuntimeError("GEMINI_API_KEY environment variable is not configured")

    sanitized_key = raw_key.strip()
    if not sanitized_key:
        raise RuntimeError("GEMINI_API_KEY environment variable contains only whitespace")

    if sanitized_key == PLACEHOLDER_KEY:
        raise RuntimeError("GEMINI_API_KEY is configured with placeholder value")

    return sanitized_key


def get_model_name():
    """Return the configured Gemini model identifier with safe fallback."""
    configured = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip()
    return configured or DEFAULT_MODEL
