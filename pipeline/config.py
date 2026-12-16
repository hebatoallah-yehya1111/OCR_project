"""Configuration loading."""
from dataclasses import dataclass
from pathlib import Path
import yaml


@dataclass
class Config:
    input_dir: str = "scans"
    output_dir: str = "out"
    provider: str = "gemini"
    model: str = "SET_ME"
    use_response_schema: bool = True
    workers: int = 2
    requests_per_minute: float = 10
    timeout_seconds: float = 120
    max_attempts: int = 5
    max_total_attempts: int = 12
    quota_stop_after: int = 5
    backoff_base_seconds: float = 2.0
    backoff_max_seconds: float = 120.0
    max_side: int = 2000
    jpeg_quality: int = 90
    blank_enabled: bool = False
    blank_ink_threshold: float = 0.002
    price_in: float | None = None
    price_out: float | None = None


def load_config(path: str = "config.yaml") -> Config:
    cfg = Config()
    p = Path(path)
    if not p.exists():
        return cfg
    raw = yaml.safe_load(p.read_text()) or {}
    for key in ("input_dir", "output_dir", "provider", "model", "use_response_schema",
                "workers", "requests_per_minute", "timeout_seconds", "max_attempts",
                "max_total_attempts", "quota_stop_after", "backoff_base_seconds", "backoff_max_seconds"):
        if key in raw:
            setattr(cfg, key, raw[key])
    img = raw.get("image") or {}
    cfg.max_side = img.get("max_side", cfg.max_side)
    cfg.jpeg_quality = img.get("jpeg_quality", cfg.jpeg_quality)
    blank = raw.get("blank") or {}
    cfg.blank_enabled = blank.get("enabled", cfg.blank_enabled)
    cfg.blank_ink_threshold = blank.get("ink_threshold", cfg.blank_ink_threshold)
    pr = raw.get("pricing") or {}
    cfg.price_in = pr.get("input_per_million")
    cfg.price_out = pr.get("output_per_million")
    return cfg
