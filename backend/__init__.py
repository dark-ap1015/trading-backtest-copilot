"""Load .env before any backend module reads the environment.

This runs first for every `backend.*` import, so the database URL, the Anthropic
client and the E2B client all see the values. Real environment variables win over .env.
"""

from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
