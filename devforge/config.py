"""Configuration management for DevForge."""

import os
import json
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class Config:
    api_key: str = ""
    model: str = "claude-sonnet-4-6"
    max_tokens: int = 8192
    project_root: Path = field(default_factory=Path.cwd)
    devforge_dir: Optional[Path] = None

    @classmethod
    def load(cls, project_root: Optional[Path] = None) -> "Config":
        root = (project_root or Path.cwd()).resolve()
        config = cls(project_root=root)
        config.devforge_dir = root / ".devforge"

        # 1. Global config
        global_cfg = Path.home() / ".devforge" / "config.json"
        if global_cfg.exists():
            try:
                data = json.loads(global_cfg.read_text(encoding="utf-8"))
                config.api_key = data.get("api_key", "")
                config.model = data.get("model", config.model)
            except (json.JSONDecodeError, OSError):
                pass

        # 2. Environment variable overrides
        config.api_key = os.environ.get("ANTHROPIC_API_KEY", config.api_key)
        if model_env := os.environ.get("DEWFORGE_MODEL"):
            config.model = model_env

        # 3. Project-local config
        project_cfg = config.devforge_dir / "config.json"
        if project_cfg.exists():
            try:
                data = json.loads(project_cfg.read_text(encoding="utf-8"))
                config.model = data.get("model", config.model)
                if data.get("max_tokens"):
                    config.max_tokens = data["max_tokens"]
            except (json.JSONDecodeError, OSError):
                pass

        return config

    def save_global(self) -> None:
        global_dir = Path.home() / ".devforge"
        global_dir.mkdir(parents=True, exist_ok=True)
        (global_dir / "config.json").write_text(
            json.dumps({"api_key": self.api_key, "model": self.model}, indent=2),
            encoding="utf-8",
        )

    def save_project(self) -> None:
        if self.devforge_dir:
            self.devforge_dir.mkdir(parents=True, exist_ok=True)
            (self.devforge_dir / "config.json").write_text(
                json.dumps({"model": self.model}, indent=2), encoding="utf-8"
            )

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)
