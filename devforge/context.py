"""Project context scanner — builds a snapshot agents can reason about."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


class ProjectContext:
    """Scans the project root and produces structured context for agents."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()

    def snapshot(self) -> str:
        """Return a compact JSON snapshot describing the project."""
        return json.dumps({
            "project_root": str(self.root),
            "project_name": self.root.name,
            "tech_stack": self._detect_stack(),
            "package_files": self._find_config_files(),
            "is_git_repo": (self.root / ".git").exists(),
            "has_tests": self._has_tests(),
        }, indent=2, ensure_ascii=False)

    def summary_for_prompt(self) -> str:
        """A human-readable paragraph suitable for inclusion in a system prompt."""
        info = json.loads(self.snapshot())
        lines = [
            f"Project: {info['project_name']}",
            f"Root: {info['project_root']}",
            f"Tech stack: {', '.join(info['tech_stack']) or 'unknown'}",
        ]
        if info["package_files"]:
            lines.append(f"Config files: {', '.join(info['package_files'])}")
        lines.append(f"Git repo: {'yes' if info['is_git_repo'] else 'no'}")
        lines.append(f"Tests found: {'yes' if info['has_tests'] else 'no'}")
        return "\n".join(lines)

    # ── detectors ──────────────────────────────────────────────────

    def _detect_stack(self) -> list[str]:
        detectors = {
            "pyproject.toml": "Python",
            "setup.py": "Python",
            "setup.cfg": "Python",
            "requirements.txt": "Python",
            "Pipfile": "Python",
            "package.json": "Node.js",
            "yarn.lock": "Node.js",
            "pnpm-lock.yaml": "Node.js",
            "tsconfig.json": "TypeScript",
            "Cargo.toml": "Rust",
            "go.mod": "Go",
            "Gemfile": "Ruby",
            "composer.json": "PHP",
            "pom.xml": "Java (Maven)",
            "build.gradle": "Java (Gradle)",
            "build.gradle.kts": "Kotlin",
            "CMakeLists.txt": "C/C++ (CMake)",
            "Makefile": "C/C++ (Make)",
            "mix.exs": "Elixir",
            "Dockerfile": "Docker",
            "docker-compose.yml": "Docker Compose",
            ".github/workflows": "GitHub Actions",
        }
        stack = []
        for filename, label in detectors.items():
            if (self.root / filename).exists():
                stack.append(label)
        # Also check for directories
        if (self.root / ".github" / "workflows").is_dir():
            stack.append("GitHub Actions")
        return sorted(set(stack))

    def _find_config_files(self) -> list[str]:
        candidates = [
            "pyproject.toml", "setup.py", "setup.cfg", "requirements.txt",
            "package.json", "tsconfig.json", "vite.config.ts", "next.config.js",
            "Cargo.toml", "go.mod", "Makefile", "CMakeLists.txt",
            "Dockerfile", "docker-compose.yml", ".github/workflows",
            "eslint.config.js", ".eslintrc.js", "prettier.config.js",
            "tailwind.config.js", "postcss.config.js",
        ]
        found = []
        for c in candidates:
            p = self.root / c
            if p.exists():
                found.append(c)
        return found

    def _has_tests(self) -> bool:
        test_dirs = ["tests", "test", "__tests__", "spec", "specs"]
        test_patterns = ["test_*.py", "*_test.py", "*.test.js", "*.test.ts",
                         "*.spec.js", "*.spec.ts", "*Test.java", "*_test.go"]
        for td in test_dirs:
            if (self.root / td).is_dir():
                return True
        for tp in test_patterns:
            if list(self.root.glob(f"**/{tp}")):
                return True
        return False

    def get_file_tree(self, max_depth: int = 3) -> str:
        """Quick file tree for display."""
        from .tools import AgentTools
        tools = AgentTools(self.root)
        return tools.get_file_tree(max_depth)
