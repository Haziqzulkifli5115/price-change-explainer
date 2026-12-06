"""One settings loader for everyone (SUBMISSION.md 3.3 rule 6): environment variables first (developers,
.env), then the installed system's settings file %APPDATA%\\PriceChangeExplainer\\settings.json written by
the first-run pop-up. The same names as .env.example. The key is never logged or sent to the browser."""
from __future__ import annotations

import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

APP = "PriceChangeExplainer"
NAMES = ["LLM_PROVIDER", "LLM_MODEL", "LLM_API_KEY", "LLM_BASE_URL", "LLM_REASONING_EFFORT",
         "PCX_EXPORTS_DIR", "PCX_COMPANY_DIR", "AI_TIMEOUT_S", "AI_MAX_RETRIES", "AI_DAILY_COST_CAP_USD", "PCX_PORT"]


def data_dir() -> Path:
    base = os.environ.get("APPDATA") or os.path.join(Path.home(), ".config")
    d = Path(base) / APP
    d.mkdir(parents=True, exist_ok=True)
    return d


def settings_file() -> Path:
    return data_dir() / "settings.json"


def program_dir() -> Path:
    """Folder of the program (PyInstaller) or of the repository (from source)."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    provider: str = "openai"
    model: str = "gpt-6-luna"
    api_key: str = ""
    base_url: str = ""
    reasoning_effort: str = ""
    exports_dir: str = ""
    company_dir: str = ""
    timeout_s: float = 25.0
    max_retries: int = 2
    daily_cost_cap_usd: float = 1.0
    port: int = 8765

    @property
    def configured(self) -> bool:
        return bool(self.exports_dir and self.company_dir and (self.provider == "fake" or self.api_key))

    def masked_key(self) -> str:
        return ("…" + self.api_key[-4:]) if len(self.api_key) >= 8 else ("set" if self.api_key else "not set")


PLACEHOLDERS = ("your-api-key-here", "your-model-name", "c:\\path\\to\\")


def _placeholder(value: str) -> bool:
    v = value.lower()
    return any(v.startswith(p) for p in PLACEHOLDERS)


def load() -> Settings:
    try:
        from dotenv import load_dotenv  # developers: .env in the working folder
        load_dotenv(override=False)
    except ImportError:
        pass
    saved: dict = {}
    f = settings_file()
    if f.exists():
        try:
            saved = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
    def get(name: str, default: str = "") -> str:
        """Environment first, then the settings file. Placeholders from .env.example count as not set."""
        env = (os.environ.get(name) or "").strip()
        if env and not _placeholder(env):
            return env
        return str(saved.get(name, default) or "").strip()
    s = Settings()
    s.provider = (get("LLM_PROVIDER", "openai") or "openai").lower()
    s.model = get("LLM_MODEL", "gpt-6-luna") or "gpt-6-luna"
    s.api_key = get("LLM_API_KEY")
    s.base_url = get("LLM_BASE_URL")
    s.reasoning_effort = get("LLM_REASONING_EFFORT").lower()
    s.exports_dir = get("PCX_EXPORTS_DIR")
    s.company_dir = get("PCX_COMPANY_DIR")
    try:
        s.timeout_s = float(get("AI_TIMEOUT_S", "25") or 25)
        s.max_retries = int(get("AI_MAX_RETRIES", "2") or 2)
        s.daily_cost_cap_usd = float(get("AI_DAILY_COST_CAP_USD", "1.0") or 1.0)
        s.port = int(get("PCX_PORT", "8765") or 8765)
    except ValueError:
        pass
    return s


def save(values: dict) -> None:
    """Writes only known names to the user's settings file (never the repository, never a log)."""
    f = settings_file()
    current = {}
    if f.exists():
        try:
            current = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            current = {}
    current.update({k: v for k, v in values.items() if k in NAMES})
    f.write_text(json.dumps(current, indent=2), encoding="utf-8")
