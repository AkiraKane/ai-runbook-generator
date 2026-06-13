"""Parse Prometheus alerting rules from YAML files."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AlertRule:
    """Represents a single Prometheus alerting rule."""

    name: str
    expr: str
    for_duration: str = ""
    labels: dict[str, str] = field(default_factory=dict)
    annotations: dict[str, str] = field(default_factory=dict)
    group_name: str = ""
    source_file: str = ""

    @property
    def severity(self) -> str:
        """Extract severity from labels, defaulting to 'unknown'."""
        return self.labels.get("severity", "unknown")

    @property
    def summary(self) -> str:
        """Extract summary from annotations."""
        return self.annotations.get("summary", "")

    @property
    def description(self) -> str:
        """Extract description from annotations."""
        return self.annotations.get("description", "")

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary representation."""
        return {
            "name": self.name,
            "expr": self.expr,
            "for": self.for_duration,
            "labels": self.labels,
            "annotations": self.annotations,
            "group_name": self.group_name,
            "source_file": self.source_file,
            "severity": self.severity,
        }


def parse_yaml_simple(content: str) -> Any:
    """Simple YAML parser for Prometheus rule files.

    Handles the subset of YAML needed for Prometheus alerting rules
    without requiring PyYAML dependency.
    """
    import json

    # Normalize indentation-based structure
    lines = content.split("\n")
    result = _parse_yaml_lines(lines, 0)
    return result


def _parse_yaml_lines(lines: list[str], min_indent: int) -> Any:
    """Recursively parse YAML-like content."""
    result: dict[str, Any] = {}
    ordered_keys: list[str] = []
    current_key: str | None = None
    current_value_lines: list[str] = []
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines and comments
        if not stripped or stripped.startswith("#"):
            i += 1
            continue

        indent = len(line) - len(line.lstrip())

        if indent < min_indent:
            break

        # Handle list items
        if stripped.startswith("- "):
            item_content = stripped[2:].strip()
            if ":" in item_content and not item_content.startswith('"'):
                # This is a dict item in a list - backtrack
                break
            else:
                # Scalar list item
                if current_key and current_value_lines:
                    result[current_key] = "\n".join(current_value_lines).strip()
                    current_value_lines = []
                if not isinstance(result.get("__list__"), list):
                    result["__list__"] = []
                result["__list__"].append(item_content)
                i += 1
                continue

        # Handle key: value pairs
        match = re.match(r'^(\s*)([\w_./-]+)\s*:\s*(.*)', line)
        if match:
            key_indent = len(match.group(1))
            key = match.group(2)
            value = match.group(3).strip()

            if key_indent < min_indent:
                break

            # Save previous key's multiline value
            if current_key and current_value_lines:
                result[current_key] = "\n".join(current_value_lines).strip()
                current_value_lines = []

            if value:
                # Inline value
                result[key] = _parse_scalar(value)
                current_key = None
            else:
                # Value is on next lines (nested structure)
                sub_lines = []
                j = i + 1
                while j < len(lines):
                    sub_line = lines[j]
                    sub_stripped = sub_line.strip()
                    if not sub_stripped or sub_stripped.startswith("#"):
                        j += 1
                        continue
                    sub_indent = len(sub_line) - len(sub_line.lstrip())
                    if sub_indent <= key_indent:
                        break
                    sub_lines.append(sub_line)
                    j += 1

                if sub_lines:
                    parsed = _parse_yaml_lines(sub_lines, key_indent + 2)
                    if isinstance(parsed, dict) and "__list__" in parsed:
                        result[key] = parsed["__list__"]
                    elif parsed is not None:
                        result[key] = parsed
                    else:
                        result[key] = ""
                else:
                    result[key] = ""
                i = j
                continue
        else:
            # Continuation of previous value
            if current_key is not None:
                current_value_lines.append(stripped)

        i += 1

    if current_key and current_value_lines:
        result[current_key] = "\n".join(current_value_lines).strip()

    return result if result else None


def _parse_scalar(value: str) -> str:
    """Parse a YAML scalar value."""
    # Remove surrounding quotes
    if (value.startswith('"') and value.endswith('"')) or (
        value.startswith("'") and value.endswith("'")
    ):
        return value[1:-1]
    return value


def parse_alert_rules_from_yaml(content: str, source_file: str = "") -> list[AlertRule]:
    """Parse alert rules from Prometheus YAML rule file content.

    Handles the standard Prometheus rule file format:
    groups:
      - name: group_name
        rules:
          - alert: AlertName
            expr: promql_expression
            for: 5m
            labels:
              severity: critical
            annotations:
              summary: "description"
    """
    rules: list[AlertRule] = []

    # Use regex-based parsing for robustness
    groups = _extract_groups(content)

    for group in groups:
        group_name = group.get("name", "default")
        raw_rules = group.get("rules", [])

        for raw_rule in raw_rules:
            if not isinstance(raw_rule, dict):
                continue
            if "alert" not in raw_rule:
                continue

            rule = AlertRule(
                name=raw_rule.get("alert", ""),
                expr=raw_rule.get("expr", ""),
                for_duration=raw_rule.get("for", ""),
                labels=raw_rule.get("labels", {}) or {},
                annotations=raw_rule.get("annotations", {}) or {},
                group_name=group_name,
                source_file=source_file,
            )
            rules.append(rule)

    return rules


def _extract_groups(content: str) -> list[dict[str, Any]]:
    """Extract groups from YAML content using line-by-line parsing."""
    lines = content.split("\n")
    groups: list[dict[str, Any]] = []
    current_group: dict[str, Any] | None = None
    current_rule: dict[str, Any] | None = None
    current_section: str | None = None
    current_dict: dict[str, str] | None = None
    current_dict_name: str = ""
    in_rules_list = False
    rule_indent = 0

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        indent = len(line) - len(line.lstrip())

        # Top-level groups list
        if stripped == "groups:" or stripped.startswith("groups:"):
            continue

        # List item for groups
        if stripped.startswith("- ") and indent <= 2:
            item = stripped[2:].strip()
            if ":" in item:
                key, val = item.split(":", 1)
                key = key.strip()
                val = val.strip()
                if key == "name" and indent <= 2:
                    if current_rule and current_group:
                        current_group.setdefault("rules", []).append(current_rule)
                        current_rule = None
                    if current_group:
                        groups.append(current_group)
                    current_group = {"name": _strip_quotes(val), "rules": []}
                    in_rules_list = False
                    continue

        # rules: key
        if stripped == "rules:" or stripped.startswith("rules:"):
            in_rules_list = True
            if stripped != "rules:":
                val = stripped.split(":", 1)[1].strip()
                if val.startswith("- "):
                    # Inline list item
                    pass
            continue

        # Rule list item
        if stripped.startswith("- ") and in_rules_list and indent >= 4:
            item = stripped[2:].strip()
            if ":" in item:
                key, val = item.split(":", 1)
                key = key.strip()
                val = val.strip()
                if key == "alert":
                    if current_rule and current_group:
                        current_group.setdefault("rules", []).append(current_rule)
                    current_rule = {"alert": _strip_quotes(val)}
                    current_section = None
                    current_dict = None
                    rule_indent = indent
                    continue

        # Key-value pairs within a rule
        if current_rule is not None and ":" in stripped and not stripped.startswith("- "):
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip()

            if key in ("labels", "annotations"):
                current_section = key
                current_dict = {}
                current_rule[key] = current_dict
                current_dict_name = key
                continue

            if key == "expr" or key == "for" or key == "alert":
                if current_dict is not None and indent > rule_indent + 2:
                    # This is inside a labels/annotations block, treat as dict entry
                    current_dict[key] = _strip_quotes(val)
                    continue
                current_dict = None
                current_section = None

            if current_dict is not None and indent > rule_indent + 2:
                # Inside labels or annotations
                current_dict[key] = _strip_quotes(val)
                continue

            if val:
                current_rule[key] = _strip_quotes(val)
            else:
                # Multi-line value
                current_rule[key] = ""

    # Finalize
    if current_rule and current_group:
        current_group.setdefault("rules", []).append(current_rule)
    if current_group:
        groups.append(current_group)

    return groups


def _strip_quotes(val: str) -> str:
    """Remove surrounding quotes from a string."""
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def parse_rules_from_file(filepath: str | Path) -> list[AlertRule]:
    """Parse alert rules from a file path."""
    path = Path(filepath)
    content = path.read_text(encoding="utf-8")
    return parse_alert_rules_from_yaml(content, source_file=str(path))


def parse_rules_from_directory(dirpath: str | Path) -> list[AlertRule]:
    """Recursively parse all YAML rule files in a directory."""
    path = Path(dirpath)
    rules: list[AlertRule] = []
    for yaml_file in sorted(path.rglob("*.y*ml")):
        try:
            rules.extend(parse_rules_from_file(yaml_file))
        except Exception as e:
            print(f"Warning: Failed to parse {yaml_file}: {e}")
    return rules
