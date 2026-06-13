"""Tests for the rule_parser module."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from src.rule_parser import (
    AlertRule,
    parse_alert_rules_from_yaml,
    parse_rules_from_directory,
    parse_rules_from_file,
)


SAMPLE_RULES_YAML = """\
groups:
  - name: infrastructure
    rules:
      - alert: HighCPUUsage
        expr: 100 - (avg by(instance) (rate(node_cpu_seconds_total{mode="idle"}[5m])) * 100) > 80
        for: 5m
        labels:
          severity: warning
          team: infra
        annotations:
          summary: "High CPU usage on {{ $labels.instance }}"
          description: "CPU usage is above 80% for more than 5 minutes."

      - alert: CriticalMemoryUsage
        expr: (1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100 > 95
        for: 2m
        labels:
          severity: critical
        annotations:
          summary: "Critical memory usage"
          description: "Memory usage is above 95%."

  - name: application
    rules:
      - alert: HighErrorRate
        expr: sum(rate(http_requests_total{code=~"5.."}[5m])) / sum(rate(http_requests_total[5m])) > 0.05
        for: 10m
        labels:
          severity: warning
          team: backend
        annotations:
          summary: "High HTTP error rate"
          description: "More than 5% of requests are returning 5xx errors."

      - alert: ServiceDown
        expr: up == 0
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "Service {{ $labels.instance }} is down"
"""


class TestAlertRuleDataclass:
    """Tests for the AlertRule dataclass."""

    def test_create_basic_rule(self) -> None:
        rule = AlertRule(name="TestAlert", expr="up == 0")
        assert rule.name == "TestAlert"
        assert rule.expr == "up == 0"
        assert rule.for_duration == ""
        assert rule.labels == {}
        assert rule.annotations == {}
        assert rule.group_name == ""
        assert rule.source_file == ""

    def test_create_full_rule(self) -> None:
        rule = AlertRule(
            name="HighCPU",
            expr="cpu > 90",
            for_duration="5m",
            labels={"severity": "critical"},
            annotations={"summary": "High CPU"},
            group_name="infra",
            source_file="rules.yml",
        )
        assert rule.name == "HighCPU"
        assert rule.for_duration == "5m"
        assert rule.labels["severity"] == "critical"

    def test_severity_from_labels(self) -> None:
        rule = AlertRule(
            name="Test",
            expr="up == 0",
            labels={"severity": "critical"},
        )
        assert rule.severity == "critical"

    def test_severity_default_unknown(self) -> None:
        rule = AlertRule(name="Test", expr="up == 0")
        assert rule.severity == "unknown"

    def test_summary_from_annotations(self) -> None:
        rule = AlertRule(
            name="Test",
            expr="up == 0",
            annotations={"summary": "Service is down"},
        )
        assert rule.summary == "Service is down"

    def test_description_from_annotations(self) -> None:
        rule = AlertRule(
            name="Test",
            expr="up == 0",
            annotations={"description": "The target is unreachable."},
        )
        assert rule.description == "The target is unreachable."

    def test_to_dict(self) -> None:
        rule = AlertRule(
            name="Test",
            expr="up == 0",
            labels={"severity": "warning"},
        )
        d = rule.to_dict()
        assert d["name"] == "Test"
        assert d["expr"] == "up == 0"
        assert d["severity"] == "warning"
        assert d["labels"] == {"severity": "warning"}


class TestParseAlertRulesFromYaml:
    """Tests for parsing rules from YAML content."""

    def test_parse_sample_rules(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        assert len(rules) == 4

    def test_rule_names(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        names = [r.name for r in rules]
        assert "HighCPUUsage" in names
        assert "CriticalMemoryUsage" in names
        assert "HighErrorRate" in names
        assert "ServiceDown" in names

    def test_rule_expressions(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        cpu_rule = next(r for r in rules if r.name == "HighCPUUsage")
        assert "node_cpu_seconds_total" in cpu_rule.expr

    def test_rule_for_duration(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        cpu_rule = next(r for r in rules if r.name == "HighCPUUsage")
        assert cpu_rule.for_duration == "5m"

    def test_rule_labels(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        cpu_rule = next(r for r in rules if r.name == "HighCPUUsage")
        assert cpu_rule.labels["severity"] == "warning"
        assert cpu_rule.labels["team"] == "infra"

    def test_rule_annotations(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        cpu_rule = next(r for r in rules if r.name == "HighCPUUsage")
        assert "High CPU" in cpu_rule.summary
        assert "CPU usage" in cpu_rule.description

    def test_rule_group_name(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        infra_rules = [r for r in rules if r.group_name == "infrastructure"]
        app_rules = [r for r in rules if r.group_name == "application"]
        assert len(infra_rules) == 2
        assert len(app_rules) == 2

    def test_rule_severity_property(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML)
        critical_rules = [r for r in rules if r.severity == "critical"]
        assert len(critical_rules) == 2

    def test_empty_yaml(self) -> None:
        rules = parse_alert_rules_from_yaml("")
        assert rules == []

    def test_no_rules_key(self) -> None:
        yaml = "groups:\n  - name: empty\n"
        rules = parse_alert_rules_from_yaml(yaml)
        assert rules == []

    def test_source_file_preserved(self) -> None:
        rules = parse_alert_rules_from_yaml(SAMPLE_RULES_YAML, source_file="test.yml")
        assert all(r.source_file == "test.yml" for r in rules)

    def test_single_rule_yaml(self) -> None:
        yaml = """\
groups:
  - name: test
    rules:
      - alert: SimpleAlert
        expr: up == 0
        labels:
          severity: critical
"""
        rules = parse_alert_rules_from_yaml(yaml)
        assert len(rules) == 1
        assert rules[0].name == "SimpleAlert"
        assert rules[0].severity == "critical"

    def test_rule_without_labels(self) -> None:
        yaml = """\
groups:
  - name: test
    rules:
      - alert: BareAlert
        expr: up == 0
"""
        rules = parse_alert_rules_from_yaml(yaml)
        assert len(rules) == 1
        assert rules[0].labels == {}
        assert rules[0].severity == "unknown"


class TestParseRulesFromFile:
    """Tests for parsing rules from file paths."""

    def test_parse_from_file(self, tmp_path: Path) -> None:
        rule_file = tmp_path / "rules.yml"
        rule_file.write_text(SAMPLE_RULES_YAML)
        rules = parse_rules_from_file(rule_file)
        assert len(rules) == 4
        assert all(r.source_file == str(rule_file) for r in rules)

    def test_parse_nonexistent_file(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError):
            parse_rules_from_file(tmp_path / "nonexistent.yml")


class TestParseRulesFromDirectory:
    """Tests for parsing rules from directories."""

    def test_parse_directory(self, tmp_path: Path) -> None:
        (tmp_path / "infra.yml").write_text(SAMPLE_RULES_YAML)
        (tmp_path / "app.yml").write_text(SAMPLE_RULES_YAML)
        rules = parse_rules_from_directory(tmp_path)
        assert len(rules) == 8  # 4 rules * 2 files

    def test_parse_nested_directory(self, tmp_path: Path) -> None:
        sub = tmp_path / "rules"
        sub.mkdir()
        (sub / "alerts.yml").write_text(SAMPLE_RULES_YAML)
        rules = parse_rules_from_directory(tmp_path)
        assert len(rules) == 4

    def test_parse_empty_directory(self, tmp_path: Path) -> None:
        rules = parse_rules_from_directory(tmp_path)
        assert rules == []

    def test_ignores_non_yaml_files(self, tmp_path: Path) -> None:
        (tmp_path / "readme.txt").write_text("not yaml")
        (tmp_path / "rules.yml").write_text(SAMPLE_RULES_YAML)
        rules = parse_rules_from_directory(tmp_path)
        assert len(rules) == 4
