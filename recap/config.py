"""Configuration loaded from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_dotenv(path: Path = ROOT / ".env") -> None:
    """Tiny .env loader (no dependency). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Config:
    cg_base: str
    cg_key: str
    cg_key_type: str  # "pro" | "demo" | ""
    min_interval_s: float
    cache_dir: Path
    web_data_dir: Path
    raw_dir: Path
    min_volume_usd: float
    llm_api_key: str
    llm_base_url: str
    llm_model: str
    font_path: Path

    @property
    def key_header(self) -> dict:
        if not self.cg_key:
            return {}
        name = "x-cg-pro-api-key" if self.cg_key_type == "pro" else "x-cg-demo-api-key"
        return {name: self.cg_key}

    @property
    def plan_label(self) -> str:
        if not self.cg_key:
            return "public (keyless)"
        return "Pro/Analyst" if self.cg_key_type == "pro" else "Demo"


def get_config() -> Config:
    load_dotenv()
    key = os.environ.get("CG_API_KEY", "").strip()
    base = os.environ.get("CG_API_BASE", "").strip()
    key_type = os.environ.get("CG_API_KEY_TYPE", "").strip().lower()
    if not key_type and key:
        key_type = "pro" if "pro-api" in base else "demo"
    if not base:
        base = "https://pro-api.coingecko.com/api/v3" if key_type == "pro" else "https://api.coingecko.com/api/v3"
    default_interval = 2.5 if key_type == "pro" else (2.2 if key else 6.5)
    return Config(
        cg_base=base.rstrip("/"),
        cg_key=key,
        cg_key_type=key_type if key else "",
        min_interval_s=float(os.environ.get("CG_MIN_INTERVAL_S", default_interval)),
        cache_dir=Path(os.environ.get("CACHE_DIR", ROOT / ".cache" / "cg")),
        web_data_dir=Path(os.environ.get("WEB_DATA_DIR", ROOT / "web" / "data")),
        raw_dir=Path(os.environ.get("RAW_DIR", ROOT / "raw")),
        min_volume_usd=float(os.environ.get("MIN_VOLUME_USD", 1_000_000)),
        llm_api_key=os.environ.get("LLM_API_KEY", "").strip(),
        llm_base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/"),
        llm_model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        font_path=Path(os.environ.get("FONT_PATH", ROOT / "assets" / "fonts" / "Inter.ttf")),
    )
