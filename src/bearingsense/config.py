"""Typed settings: environment variables for paths, YAML for experiments."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Paths and service options, read from ``BEARINGSENSE_*`` variables or ``.env``."""

    model_config = SettingsConfigDict(
        env_prefix="BEARINGSENSE_", env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    data_dir: Path = Path("data")
    artifacts_dir: Path = Path("artifacts")
    published_dir: Path = Path("published")
    device: str = "auto"
    log_level: str = "INFO"
    allowed_origins: list[str] = Field(default=["http://localhost:5473"])
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    embedding_model: str = ""
    llm_timeout_s: float = 60.0
    web_dir: Path = Path("web/dist")

    @property
    def console_dir(self) -> Path:
        """Own results when they exist, otherwise the published ones."""
        own = (self.artifacts_dir / "assets").exists()
        return self.artifacts_dir if own else self.published_dir

    @property
    def archive(self) -> Path:
        """Downloaded archive."""
        return self.data_dir / "download" / "recordings.zip"

    @property
    def raw_dir(self) -> Path:
        """Extracted CSV files."""
        return self.data_dir / "raw"

    @property
    def recordings_dir(self) -> Path:
        """Converted Parquet recordings."""
        return self.data_dir / "recordings"

    @property
    def features_dir(self) -> Path:
        """Feature tables."""
        return self.data_dir / "features"


class StrictModel(BaseModel):
    """Configuration block that rejects unknown keys."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ExperimentConfig(StrictModel):
    """Options shared by every training and evaluation run."""

    seed: int = 20120
    jobs: int = Field(default=6, ge=1)
    interval_level: float = Field(default=0.9, gt=0, lt=1)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings."""
    return Settings()


def load_experiment(path: Path) -> ExperimentConfig:
    """Read and validate an experiment file."""
    return ExperimentConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")) or {})
