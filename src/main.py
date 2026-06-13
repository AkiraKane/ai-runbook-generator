"""CLI entry point for AI Runbook Generator."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.llm import LLMClient, LLMError
from src.rule_parser import AlertRule, parse_rules_from_directory, parse_rules_from_file


RUNBOOK_SYSTEM_PROMPT = """You are an expert SRE / DevOps engineer. Given a Prometheus alerting rule, generate a comprehensive runbook. Include:

1. **Alert Summary**: What this alert means
2. **Severity Assessment**: Impact and urgency
3. **Possible Causes**: Common root causes
4. **Investigation Steps**: Step-by-step debugging commands and checks
5. **Resolution Steps**: How to fix the issue
6. **Escalation**: When and whom to escalate to
7. **Prevention**: How to prevent recurrence

Be specific with commands (kubectl, promql, curl, etc.). Output in Markdown format."""


def generate_runbook_prompt(rule: AlertRule) -> str:
    """Build a prompt for generating a runbook from an alert rule."""
    parts = [
        f"Alert Name: {rule.name}",
        f"PromQL Expression: {rule.expr}",
        f"Severity: {rule.severity}",
    ]
    if rule.for_duration:
        parts.append(f"Duration (for): {rule.for_duration}")
    if rule.summary:
        parts.append(f"Summary: {rule.summary}")
    if rule.description:
        parts.append(f"Description: {rule.description}")
    if rule.labels:
        labels_str = ", ".join(f"{k}={v}" for k, v in rule.labels.items())
        parts.append(f"Labels: {labels_str}")
    if rule.group_name:
        parts.append(f"Rule Group: {rule.group_name}")

    return "\n".join(parts)


def generate_runbook(rule: AlertRule, client: LLMClient) -> str:
    """Generate a runbook for a single alert rule."""
    prompt = generate_runbook_prompt(rule)
    return client.generate(prompt, system=RUNBOOK_SYSTEM_PROMPT)


def write_runbook(name: str, content: str, output_dir: Path) -> Path:
    """Write a runbook to a markdown file."""
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_name = name.replace(" ", "_").replace("/", "_").lower()
    filepath = output_dir / f"{safe_name}_runbook.md"
    filepath.write_text(content, encoding="utf-8")
    return filepath


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser."""
    parser = argparse.ArgumentParser(
        description="Generate runbooks from Prometheus alerting rules using AI",
    )
    sub = parser.add_subparsers(dest="command")

    # generate command
    gen = sub.add_parser("generate", help="Generate runbooks from rule files")
    gen.add_argument(
        "path",
        help="Path to a rule file or directory of rule files",
    )
    gen.add_argument(
        "-o", "--output-dir",
        default="./runbooks",
        help="Output directory for generated runbooks (default: ./runbooks)",
    )
    gen.add_argument(
        "--ollama-url",
        default=None,
        help="Ollama server URL (default: http://localhost:11434)",
    )
    gen.add_argument(
        "--ollama-model",
        default=None,
        help="Ollama model name (default: llama3)",
    )
    gen.add_argument(
        "--openai-key",
        default=None,
        help="OpenAI API key for fallback",
    )
    gen.add_argument(
        "--dry-run",
        action="store_true",
        help="List rules without generating runbooks",
    )

    # list command
    ls = sub.add_parser("list", help="List all alert rules in files")
    ls.add_argument("path", help="Path to a rule file or directory")

    return parser


def cmd_generate(args: argparse.Namespace) -> int:
    """Handle the generate command."""
    path = Path(args.path)
    if path.is_dir():
        rules = parse_rules_from_directory(path)
    elif path.is_file():
        rules = parse_rules_from_file(path)
    else:
        print(f"Error: Path not found: {path}", file=sys.stderr)
        return 1

    if not rules:
        print("No alert rules found.", file=sys.stderr)
        return 1

    print(f"Found {len(rules)} alert rule(s).")

    if args.dry_run:
        for rule in rules:
            print(f"  [{rule.severity}] {rule.name}: {rule.summary or rule.expr[:80]}")
        return 0

    client = LLMClient(
        ollama_url=args.ollama_url,
        ollama_model=args.ollama_model,
        openai_api_key=args.openai_key,
    )
    output_dir = Path(args.output_dir)

    for i, rule in enumerate(rules, 1):
        print(f"[{i}/{len(rules)}] Generating runbook for: {rule.name}...")
        try:
            content = generate_runbook(rule, client)
            filepath = write_runbook(rule.name, content, output_dir)
            print(f"  -> Written to {filepath}")
        except LLMError as e:
            print(f"  -> Error: {e}", file=sys.stderr)

    print(f"\nDone. Runbooks written to {output_dir}/")
    return 0


def cmd_list(args: argparse.Namespace) -> int:
    """Handle the list command."""
    path = Path(args.path)
    if path.is_dir():
        rules = parse_rules_from_directory(path)
    elif path.is_file():
        rules = parse_rules_from_file(path)
    else:
        print(f"Error: Path not found: {path}", file=sys.stderr)
        return 1

    if not rules:
        print("No alert rules found.")
        return 0

    print(f"Found {len(rules)} alert rule(s):\n")
    for rule in rules:
        print(f"  Alert:    {rule.name}")
        print(f"  Severity: {rule.severity}")
        print(f"  Expr:     {rule.expr[:100]}{'...' if len(rule.expr) > 100 else ''}")
        if rule.for_duration:
            print(f"  For:      {rule.for_duration}")
        if rule.summary:
            print(f"  Summary:  {rule.summary}")
        if rule.source_file:
            print(f"  Source:   {rule.source_file}")
        print()

    return 0


def main(argv: list[str] | None = None) -> int:
    """Main entry point."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "generate":
        return cmd_generate(args)
    elif args.command == "list":
        return cmd_list(args)
    else:
        parser.print_help()
        return 0


if __name__ == "__main__":
    sys.exit(main())
