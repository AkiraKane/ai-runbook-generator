# AI Runbook Generator

**Day 20** of the DevOps + AI project series.

Automatically generate comprehensive runbooks from your Prometheus alerting rules using LLM (Ollama or OpenAI).

## Features

- Parse Prometheus alerting rules from YAML files
- AI-powered runbook generation with structured sections
- Supports Ollama (local) with OpenAI API fallback
- Dry-run mode to preview rules before generating
- Batch processing of entire rule directories
- CLI interface for easy integration into workflows

## Architecture

```
prometheus-rules.yml --> rule_parser.py --> AlertRule dataclasses
                                                |
                                                v
                                        llm.py (Ollama/OpenAI)
                                                |
                                                v
                                        runbooks/*.md
```

## Requirements

- Python 3.11+
- Ollama running at localhost:11434 (or OpenAI API key)
- No external Python dependencies (stdlib only)

## Quick Start

```bash
# List rules in a file
python -m src.main list /path/to/rules.yml

# Generate runbooks (dry run)
python -m src.main generate /path/to/rules/ --dry-run

# Generate runbooks with Ollama
python -m src.main generate /path/to/rules/ -o ./runbooks

# Generate with OpenAI fallback
python -m src.main generate /path/to/rules/ --openai-key sk-...

# Run with Docker Compose
docker compose up
```

## Running Tests

```bash
python -m pytest tests/ -v
```

## Project Structure

```
ai-runbook-generator/
  src/
    rule_parser.py   - Prometheus rule YAML parser (AlertRule dataclass)
    llm.py           - LLM client with Ollama/OpenAI fallback
    main.py          - CLI entry point
  tests/
    test_rule_parser.py - Unit tests for rule parser
  Dockerfile
  docker-compose.yml
  .github/workflows/ci.yml
```
