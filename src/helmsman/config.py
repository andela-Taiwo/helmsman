"""Configuration. Every value has a development default and can be set from the environment."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Strategy(StrEnum):
    LEAST_ALLOCATED = "least-allocated"
    FIRST_FIT = "first-fit"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HELMSMAN_", env_file=".env", extra="ignore")

    state_path: Path = Path("./helmsman.db")
    scheduler_strategy: Strategy = Strategy.LEAST_ALLOCATED
    node_count: int = Field(default=3, ge=1)
