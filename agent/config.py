"""Shared settings. Each value can be overridden with an environment variable."""
import os
from pathlib import Path

WEBSITE_URL = os.getenv("TEST_WEBSITE", "https://example.com")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:7b")
REPORTS_DIR = Path(os.getenv("REPORTS_DIR", "reports"))

try:
    PAGE_TIMEOUT_MS = int(os.getenv("PAGE_TIMEOUT_MS", "60000"))
except ValueError:
    raise RuntimeError("PAGE_TIMEOUT_MS must be a positive integer")

if PAGE_TIMEOUT_MS <= 0:
    raise RuntimeError("PAGE_TIMEOUT_MS must be a positive integer")
