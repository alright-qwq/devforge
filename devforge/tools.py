"""Agent tools — functions agents call to interact with the codebase."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

# Files we're willing to read/search (by extension)
TEXT_EXTENSIONS = {
    ".py", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs",
    ".rs", ".go", ".java", ".kt", ".swift", ".scala",
    ".rb", ".php", ".ex", ".exs", ".erl", ".hs", ".clj",
    ".c", ".cpp", ".cc", ".h", ".hpp", ".cs", ".fs",
    ".html", ".css", ".scss", ".less", ".sass",
    ".json", ".yaml", ".yml", ".toml", ".xml", ".ini", ".cfg",
    ".md", ".rst", ".txt", ".log",
    ".sh", ".bash", ".zsh", ".ps1", ".bat",
    ".sql", ".graphql", ".proto",
    ".toml", ".lock",
    "Dockerfile", "Makefile", "CMakeLists.txt",
    ".env.example", ".env.sample",
}

SKIP_DIRS = {"node_modules", "__pycache__", ".git", ".svn", "dist", "build", "target", ".next", ".nuxt", "vendor", "venv", ".venv", "env", ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "coverage"}


class AgentTools:
    """Sandboxed tool set for AI agents to explore and manipulate the project."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()

    # ── helpers ────────────────────────────────────────────────────

    def _resolve(self, rel: str) -> Path:
        """Resolve a relative path, preventing traversal outside project root."""
        candidate = (self.project_root / rel).resolve()
        if not str(candidate).startswith(str(self.project_root)):
            raise ValueError(f"Path traversal blocked: {rel}")
        return candidate

    def _is_text_file(self, path: Path) -> bool:
        if path.suffix in TEXT_EXTENSIONS or path.name in TEXT_EXTENSIONS:
            return True
        return False

    # ── tools ──────────────────────────────────────────────────────

    def read_file(self, path: str, start_line: int = 0, end_line: int = -1) -> str:
        """Read a file from the project. Returns file contents or error."""
        try:
            full = self._resolve(path)
        except ValueError as e:
            return f"Error: {e}"

        if not full.exists():
            return f"Error: file not found → {path}"
        if not full.is_file():
            return f"Error: not a file → {path}"

        try:
            text = full.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            return f"Error: binary file, cannot read → {path}"
        except OSError as e:
            return f"Error reading {path}: {e}"

        lines = text.splitlines(keepends=True)
        if end_line == -1 or end_line > len(lines):
            end_line = len(lines)
        if start_line < 0:
            start_line = 0

        result = "".join(lines[start_line:end_line])

        # Include line-number prefix for readability
        numbered = []
        for i, line in enumerate(result.splitlines(keepends=True), start=start_line + 1):
            numbered.append(f"{i:>5}│{line}")
        output = "".join(numbered)

        if len(output) > 60000:
            output = output[:60000] + "\n… [truncated at 60 000 chars]"
        return output

    def list_files(self, directory: str = ".", pattern: str = "*") -> str:
        """Recursively list files matching a glob pattern."""
        try:
            base = self._resolve(directory)
        except ValueError as e:
            return f"Error: {e}"

        if not base.exists():
            return f"Error: directory not found → {directory}"

        results: list[str] = []
        for p in sorted(base.rglob(pattern)):
            if not p.is_file():
                continue
            # Skip hidden / vendored dirs
            parts = set(p.relative_to(self.project_root).parts)
            if parts & SKIP_DIRS:
                continue
            results.append(str(p.relative_to(self.project_root)))

        if not results:
            return "(no files matched)"
        return "\n".join(results[:300])

    def search_code(self, query: str, path: str = ".") -> str:
        """Search project source files for a regex pattern. Returns up to 40 matches."""
        try:
            base = self._resolve(path)
        except ValueError as e:
            return f"Error: {e}"

        try:
            pattern = re.compile(query, re.IGNORECASE)
        except re.error as e:
            return f"Error: invalid regex → {e}"

        matches: list[str] = []
        for p in sorted(base.rglob("*")):
            if not p.is_file() or not self._is_text_file(p):
                continue
            rel = p.relative_to(self.project_root)
            if set(rel.parts) & SKIP_DIRS:
                continue
            try:
                for i, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if pattern.search(line):
                        matches.append(f"{rel}:{i}: {line.strip()[:200]}")
                        if len(matches) >= 40:
                            break
            except OSError:
                continue
            if len(matches) >= 40:
                break

        return "\n".join(matches) if matches else "No matches."

    def run_command(self, command: str) -> str:
        """Run a safe shell command inside the project root."""
        ALLOWED = {
            "git", "python", "python3", "node", "npm", "npx", "yarn", "pnpm",
            "pip", "pip3", "cargo", "go", "rustc",
            "ls", "dir", "cat", "echo", "wc", "sort", "uniq", "head", "tail",
            "find", "xargs", "touch", "mkdir", "cp", "mv", "rm",
        }
        cmd_parts = command.split()
        if not cmd_parts:
            return "Error: empty command"
        if cmd_parts[0] not in ALLOWED:
            return f"Error: '{cmd_parts[0]}' not in allowed commands"

        try:
            proc = subprocess.run(
                command, shell=True, cwd=str(self.project_root),
                capture_output=True, text=True, timeout=30,
            )
        except subprocess.TimeoutExpired:
            return "Error: command timed out after 30 s"
        except OSError as e:
            return f"Error: {e}"

        out = proc.stdout
        if proc.stderr:
            out += "\n[stderr]\n" + proc.stderr
        if len(out) > 12000:
            out = out[:12000] + "\n… [truncated]"
        return out or "(no output)"

    def get_git_diff(self) -> str:
        """Return unified diff of uncommitted changes (staged + unstaged)."""
        try:
            staged = subprocess.run(
                "git diff --staged", shell=True, cwd=str(self.project_root),
                capture_output=True, text=True, timeout=10,
            ).stdout
            unstaged = subprocess.run(
                "git diff", shell=True, cwd=str(self.project_root),
                capture_output=True, text=True, timeout=10,
            ).stdout
            combined = (staged + unstaged).strip()
            if len(combined) > 10000:
                combined = combined[:10000] + "\n… [truncated]"
            return combined or "(clean — no changes)"
        except OSError as e:
            return f"Error: {e}"

    def get_git_status(self) -> str:
        """Return short git status."""
        try:
            r = subprocess.run(
                "git status --short --branch", shell=True, cwd=str(self.project_root),
                capture_output=True, text=True, timeout=10,
            )
            return r.stdout.strip() or "(clean)"
        except OSError as e:
            return f"Error: {e}"

    def get_git_log(self, count: int = 10) -> str:
        """Return the last *count* commits in one-line format."""
        try:
            r = subprocess.run(
                f"git log --oneline -{max(1, min(count, 50))}", shell=True,
                cwd=str(self.project_root), capture_output=True, text=True, timeout=10,
            )
            return r.stdout.strip() or "(no commits)"
        except OSError as e:
            return f"Error: {e}"

    def get_file_tree(self, max_depth: int = 3) -> str:
        """Return an ASCII tree of the project directory."""

        def _walk(path: Path, depth: int, prefix: str) -> list[str]:
            if depth > max_depth:
                return []
            try:
                entries = sorted(path.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            except (PermissionError, OSError):
                return []

            lines: list[str] = []
            visible = [
                e for e in entries
                if not (e.name.startswith(".") and e.name != ".env.example")
                and e.name not in SKIP_DIRS
            ]
            for i, entry in enumerate(visible):
                is_last = i == len(visible) - 1
                branch = "└── " if is_last else "├── "
                lines.append(f"{prefix}{branch}{entry.name}{'/' if entry.is_dir() else ''}")

                if entry.is_dir() and depth < max_depth:
                    ext = "    " if is_last else "│   "
                    lines.extend(_walk(entry, depth + 1, prefix + ext))
            return lines

        return "\n".join(_walk(self.project_root, 0, ""))

    # ── tool definitions (Anthropic format) ────────────────────────

    def get_tool_definitions(self) -> list[dict]:
        return [
            {
                "name": "read_file",
                "description": "Read a project file with line numbers. Use to examine source code, config, or documentation.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Path relative to project root."},
                        "start_line": {"type": "integer", "description": "0-indexed start line (default 0)."},
                        "end_line": {"type": "integer", "description": "Exclusive end line (default -1 = read all)."},
                    },
                    "required": ["path"],
                },
            },
            {
                "name": "list_files",
                "description": "List files recursively under a directory. Good for exploring project structure.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "directory": {"type": "string", "description": "Directory relative to project root. Default '.'"},
                        "pattern": {"type": "string", "description": "Glob pattern, e.g. '*.py'. Default '*'"},
                    },
                },
            },
            {
                "name": "search_code",
                "description": "Search source files with a regex. Use to find definitions, usages, or error strings.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Regex or literal string to search for."},
                        "path": {"type": "string", "description": "Subdirectory to search. Default '.'"},
                    },
                    "required": ["query"],
                },
            },
            {
                "name": "run_command",
                "description": "Run a safe CLI command (git, python, node, npm, pip, cargo, go, and common utils).",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Shell command to execute inside the project root."},
                    },
                    "required": ["command"],
                },
            },
            {
                "name": "get_git_diff",
                "description": "Show the unified diff of all uncommitted changes (staged + unstaged).",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_git_status",
                "description": "Show short git status with branch info.",
                "input_schema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_git_log",
                "description": "Show recent git commit history.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "count": {"type": "integer", "description": "Number of commits (default 10, max 50)."},
                    },
                },
            },
            {
                "name": "get_file_tree",
                "description": "Show the project directory tree. Useful for understanding project structure.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "max_depth": {"type": "integer", "description": "Max directory depth (default 3)."},
                    },
                },
            },
        ]

    def execute_tool(self, name: str, params: dict) -> str:
        """Dispatch a tool call by name."""
        method = getattr(self, name, None)
        if method is None:
            return f"Error: unknown tool '{name}'"
        try:
            return method(**params)
        except TypeError as e:
            return f"Error: bad arguments for '{name}' — {e}"
        except Exception as e:
            return f"Error in '{name}': {e}"
