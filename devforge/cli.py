"""CLI — click-based command-line interface with rich output."""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import click
from rich.console import Console
from rich.panel import Panel
from rich.markdown import Markdown
from rich.table import Table
from rich.text import Text
from rich.live import Live
from rich.spinner import Spinner
from rich import box

from . import __version__
from .config import Config
from .context import ProjectContext
from .orchestrator import Orchestrator

console = Console(highlight=False)


# ── helpers ────────────────────────────────────────────────────────

def _load_config() -> Config:
    """Load config; print helpful error and exit if API key is missing."""
    try:
        cfg = Config.load()
    except Exception as e:
        console.print(f"[red]Failed to load config: {e}[/red]")
        raise SystemExit(1)

    if not cfg.is_configured:
        console.print(
            "\n[bold yellow][WARNING] ANTHROPIC_API_KEY is not set.[/bold yellow]\n\n"
            "  Set it with one of:\n"
            "    [cyan]devforge config --set-api-key YOUR_KEY[/cyan]\n"
            "    [cyan]export ANTHROPIC_API_KEY=YOUR_KEY[/cyan]\n"
        )
        raise SystemExit(1)
    return cfg


def _run_agent(agent_name: str, prompt: str, cfg: Config | None = None) -> None:
    """Run an agent and pretty-print its result."""
    if cfg is None:
        cfg = _load_config()
    orch = Orchestrator(cfg)
    try:
        with console.status(f"[bold green]{agent_name}[/bold green] is thinking...", spinner="dots"):
            result = orch.run_agent(agent_name, prompt)
    finally:
        orch.close()

    if result.success:
        console.print(Markdown(result.content))
        if result.tool_calls_made:
            console.print(
                Text(f"  (used {result.tool_calls_made} tool calls)", style="dim italic")
            )
    else:
        console.print(f"[red]Error:[/red] {result.error}")


# ── CLI group ──────────────────────────────────────────────────────

@click.group()
@click.version_option(__version__, prog_name="devforge")
@click.pass_context
def cli(ctx: click.Context) -> None:
    """DevForge -- AI-powered development companion for solo developers.

    A suite of specialized AI agents that help you review code, plan features,
    write documentation, and debug issues -- right from your terminal.
    """
    ctx.ensure_object(dict)


# ── init ───────────────────────────────────────────────────────────

@cli.command()
@click.option("--api-key", "-k", help="Anthropic API key")
@click.option("--model", "-m", default="claude-sonnet-4-6", help="Claude model to use")
def init(api_key: str | None, model: str) -> None:
    """Initialize DevForge in the current project directory."""
    root = Path.cwd().resolve()
    cfg = Config.load(root)

    if api_key:
        cfg.api_key = api_key
        cfg.save_global()
    cfg.model = model
    cfg.save_project()

    # Scan project
    ctx = ProjectContext(root)
    info = ctx.snapshot()

    console.print()
    console.print(Panel.fit(
        f"[bold cyan]DevForge v{__version__}[/bold cyan] initialized in [bold]{root.name}[/bold]",
        border_style="cyan",
    ))

    # Show project summary
    import json
    data = json.loads(info)

    table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
    table.add_column(style="bold cyan")
    table.add_column()
    table.add_row("Project", data["project_name"])
    table.add_row("Tech stack", ", ".join(data["tech_stack"]) or "(auto-detect on first use)")
    table.add_row("Git repo", "yes" if data["is_git_repo"] else "no")
    table.add_row("Tests", "found" if data["has_tests"] else "not found")
    table.add_row("Model", cfg.model)
    table.add_row("API key", "configured" if cfg.is_configured else "[yellow]not set[/yellow]")

    console.print(table)
    console.print()

    if not cfg.is_configured:
        console.print(
            "[yellow]Set your API key with:[/yellow] "
            "[cyan]devforge config --set-api-key YOUR_KEY[/cyan]\n"
        )


# ── review ─────────────────────────────────────────────────────────

@cli.command()
@click.option("--focus", "-f", help="Specific area to review (e.g. 'security', 'performance')")
@click.option("--file", "-p", "target_file", help="Review a specific file instead of diff")
def review(focus: str | None, target_file: str | None) -> None:
    """Review code changes (or a specific file) for bugs and improvements."""
    cfg = _load_config()

    if target_file:
        prompt = (
            f"Please review the file `{target_file}` thoroughly. "
            f"Read the file, understand its purpose, and provide a complete code review."
        )
    elif focus:
        prompt = (
            f"Review the current uncommitted changes, focusing especially on **{focus}**. "
            f"Start with get_git_diff and get_git_status."
        )
    else:
        prompt = (
            "Review the current uncommitted changes for bugs, security issues, "
            "performance problems, and maintainability concerns. Start with get_git_diff and get_git_status."
        )

    _run_agent("reviewer", prompt, cfg)


# ── plan ───────────────────────────────────────────────────────────

@cli.command()
@click.argument("feature", required=True)
@click.option("--detail", "-d", type=click.Choice(["brief", "normal", "deep"]), default="normal",
              help="Level of detail in the plan")
def plan(feature: str, detail: str) -> None:
    """Create an implementation plan for a feature or task.

    FEATURE is a description of what you want to build.
    """
    cfg = _load_config()

    detail_hint = {
        "brief": "Keep the plan concise — focus on key decisions and task order.",
        "normal": "Provide a balanced plan with architecture, task breakdown, and risks.",
        "deep": "Go deep — detailed file-level breakdown, code snippets for complex parts, exhaustive edge cases.",
    }

    prompt = (
        f"I need an implementation plan for:\n\n{feature}\n\n"
        f"{detail_hint[detail]}\n\n"
        f"First explore the project with get_file_tree and read key config files. "
        f"Then read relevant existing code before producing the plan."
    )

    _run_agent("planner", prompt, cfg)


# ── docs ───────────────────────────────────────────────────────────

@cli.command()
@click.argument("path", required=False, default=".")
@click.option("--format", "-f", "fmt", type=click.Choice(["module", "api", "readme"]),
              default="module", help="Documentation format")
def docs(path: str, fmt: str) -> None:
    """Generate documentation for code at PATH."""
    cfg = _load_config()

    format_instructions = {
        "module": "Document the module's public API: classes, functions, types. Include parameter and return types.",
        "api": "Document as REST API endpoints: method, path, params, auth, responses.",
        "readme": "Generate a project-level README with Overview, Quick Start, Architecture, and API sections.",
    }

    prompt = (
        f"Generate documentation for `{path}`.\n\n"
        f"{format_instructions[fmt]}\n\n"
        f"Start by exploring the target with list_files and read_file. "
        f"Only document what actually exists in the code — don't invent anything."
    )

    _run_agent("docwriter", prompt, cfg)


# ── debug ──────────────────────────────────────────────────────────

@cli.command()
@click.argument("error", required=True)
@click.option("--context", "-c", "ctx_lines", type=int, default=5,
              help="Lines of context around the error location")
def debug(error: str, ctx_lines: int) -> None:
    """Diagnose an error and suggest a fix.

    ERROR can be an error message, stack trace, or description of unexpected behavior.
    """
    cfg = _load_config()

    prompt = (
        f"I'm getting this error:\n\n```\n{error}\n```\n\n"
        f"Diagnose the root cause and suggest a fix. "
        f"Use search_code to find the relevant code, then read_file to understand the context. "
        f"Provide a concrete fix with file paths and line numbers."
    )

    _run_agent("troubleshooter", prompt, cfg)


# ── status ─────────────────────────────────────────────────────────

@cli.command()
def status() -> None:
    """Show project overview and task board."""
    cfg = Config.load()
    ctx = ProjectContext(cfg.project_root)

    console.print()
    console.print(Panel.fit(
        f"[bold cyan]Project: {cfg.project_root.name}[/bold cyan]",
        border_style="cyan",
    ))

    # Project info
    console.print(ctx.summary_for_prompt())
    console.print()

    # Git status (if available)
    from .tools import AgentTools
    tools = AgentTools(cfg.project_root)
    git_status = tools.get_git_status()
    if git_status and git_status != "(clean)":
        console.print("[bold]Git Status:[/bold]")
        console.print(git_status)
        console.print()

    # Task board (if DB exists)
    db_path = cfg.devforge_dir / "devforge.db"
    if db_path.exists():
        from .db import Database
        db = Database(db_path)
        tasks = db.get_tasks()
        db.close()

        if tasks:
            table = Table(title="Task Board", box=box.SIMPLE_HEAVY)
            table.add_column("ID", style="dim")
            table.add_column("Status")
            table.add_column("Priority")
            table.add_column("Title")
            table.add_column("Complexity")

            status_styles = {
                "pending": "yellow",
                "in_progress": "bold blue",
                "done": "green",
                "blocked": "red",
            }

            for t in tasks:
                st = t.get("status", "pending")
                table.add_row(
                    str(t["id"]),
                    f"[{status_styles.get(st, 'white')}]{st}[/]",
                    "HIGH" if t.get("priority", 0) >= 2 else ("MED" if t.get("priority", 0) == 1 else "LOW"),
                    t["title"],
                    t.get("complexity", "-"),
                )
            console.print(table)
            console.print()
        else:
            console.print("[dim]No tasks yet. Create one with [cyan]devforge plan[/cyan].[/dim]\n")
    else:
        console.print("[dim]Run [cyan]devforge plan[/cyan] to create your first task plan.[/dim]\n")


# ── config ─────────────────────────────────────────────────────────

@cli.command()
@click.option("--set-api-key", "-k", help="Set the Anthropic API key globally")
@click.option("--model", "-m", help="Set the default Claude model")
@click.option("--show", "-s", is_flag=True, help="Show current configuration")
def config_cmd(set_api_key: str | None, model: str | None, show: bool) -> None:
    """Manage DevForge configuration."""
    cfg = Config.load()

    changed = False
    if set_api_key:
        cfg.api_key = set_api_key
        cfg.save_global()
        console.print("[green][OK][/green] API key saved to ~/.devforge/config.json")
        changed = True
    if model:
        cfg.model = model
        cfg.save_project()
        console.print(f"[green][OK][/green] Model set to [bold]{model}[/bold] for this project")
        changed = True

    if show or not changed:
        console.print()
        table = Table(box=box.SIMPLE, show_header=False, padding=(0, 2))
        table.add_column(style="bold cyan")
        table.add_column()
        table.add_row("API key", "********" if cfg.api_key else "[red](not set)[/red]")
        table.add_row("Model", cfg.model)
        table.add_row("Project root", str(cfg.project_root))
        table.add_row("DevForge dir", str(cfg.devforge_dir))
        console.print(table)
        console.print()


# ── chat ───────────────────────────────────────────────────────────

@cli.command()
@click.option("--agent", "-a", "agent_name", default="troubleshooter",
              type=click.Choice(["reviewer", "planner", "docwriter", "troubleshooter"]),
              help="Which agent to chat with")
@click.option("--message", "-m", "initial_message", help="Initial message (skip interactive mode)")
def chat(agent_name: str, initial_message: str | None) -> None:
    """Interactive chat with a DevForge agent."""
    cfg = _load_config()
    orch = Orchestrator(cfg)
    agent = orch.create_agent(agent_name)

    console.print()
    console.print(Panel.fit(
        f"[bold cyan]Chatting with {agent_name}[/bold cyan]\n"
        f"[dim]{agent.description}[/dim]\n\n"
        "Type your message, or [cyan]/exit[/cyan] to quit, [cyan]/clear[/cyan] to reset history.",
        border_style="cyan",
    ))

    try:
        if initial_message:
            _chat_turn(agent, initial_message)

        while True:
            try:
                user_input = click.prompt(
                    Text("\nYou", style="bold green"),
                    prompt_suffix=" › ",
                )
            except (EOFError, KeyboardInterrupt):
                console.print("\n[dim]Goodbye![/dim]")
                break

            if user_input.strip() == "/exit":
                console.print("[dim]Goodbye![/dim]")
                break
            if user_input.strip() == "/clear":
                agent.memory.clear()
                console.print("[dim]History cleared.[/dim]")
                continue
            if not user_input.strip():
                continue

            _chat_turn(agent, user_input)
    finally:
        orch.close()


def _chat_turn(agent, user_message: str) -> None:
    """Run one turn of interactive chat."""
    console.print()
    with console.status(f"[bold green]{agent.name}[/bold green] thinking...", spinner="dots"):
        result = agent.run(user_message)
    if result.success:
        console.print(Markdown(result.content))
    else:
        console.print(f"[red]Error:[/red] {result.error}")


# ── entry point ────────────────────────────────────────────────────

def main() -> None:
    """Entry point for the CLI."""
    try:
        cli(standalone_mode=False)
    except click.ClickException as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        console.print("\n[dim]Cancelled.[/dim]")
        sys.exit(0)


if __name__ == "__main__":
    main()
