"""Tests for schema validation — ensures malformed Claude outputs are caught."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai._prompts import ROLE_TOOL, CLUSTER_TOOL, FINANCIAL_TOOL


def validate_tool_output(tool_def: dict, output: dict) -> list[str]:
    """Validate an output dict against a tool definition. Returns list of errors."""
    errors = []
    schema = tool_def["input_schema"]
    required = schema.get("required", [])
    props = schema.get("properties", {})

    for field in required:
        if field not in output:
            errors.append(f"Missing required field: {field}")

    for key, value in output.items():
        if key not in props:
            errors.append(f"Unexpected field: {key}")
            continue
        prop_schema = props[key]
        if prop_schema.get("type") == "string" and "enum" in prop_schema:
            if value not in prop_schema["enum"]:
                errors.append(f"Field '{key}' value '{value}' not in enum {prop_schema['enum']}")
        if prop_schema.get("type") == "number":
            if not isinstance(value, (int, float)):
                errors.append(f"Field '{key}' expected number, got {type(value).__name__}")
            minimum = prop_schema.get("minimum")
            maximum = prop_schema.get("maximum")
            if minimum is not None and value < minimum:
                errors.append(f"Field '{key}' value {value} below minimum {minimum}")
            if maximum is not None and value > maximum:
                errors.append(f"Field '{key}' value {value} above maximum {maximum}")

    return errors


class TestRoleOutputValidation:
    def test_valid_output(self):
        output = {
            "role": "associate",
            "confidence": 0.75,
            "rationale": "Connected via traveled_with edges.",
        }
        errors = validate_tool_output(ROLE_TOOL, output)
        assert errors == []

    def test_missing_required_field(self):
        output = {"role": "associate", "confidence": 0.75}
        errors = validate_tool_output(ROLE_TOOL, output)
        assert len(errors) == 1
        assert "rationale" in errors[0]

    def test_invalid_role_enum(self):
        output = {
            "role": "superhero",
            "confidence": 0.75,
            "rationale": "test",
        }
        errors = validate_tool_output(ROLE_TOOL, output)
        assert len(errors) == 1
        assert "not in enum" in errors[0]

    def test_confidence_out_of_range(self):
        output = {
            "role": "associate",
            "confidence": 1.5,
            "rationale": "test",
        }
        errors = validate_tool_output(ROLE_TOOL, output)
        assert len(errors) == 1
        assert "above maximum" in errors[0]

    def test_confidence_negative(self):
        output = {
            "role": "associate",
            "confidence": -0.1,
            "rationale": "test",
        }
        errors = validate_tool_output(ROLE_TOOL, output)
        assert len(errors) == 1
        assert "below minimum" in errors[0]

    def test_unexpected_field(self):
        output = {
            "role": "associate",
            "confidence": 0.75,
            "rationale": "test",
            "extra_field": "unexpected",
        }
        errors = validate_tool_output(ROLE_TOOL, output)
        assert len(errors) == 1
        assert "Unexpected" in errors[0]

    def test_all_valid_roles(self):
        from scripts.ai._prompts import ROLE_TOOL
        valid_roles = ROLE_TOOL["input_schema"]["properties"]["role"]["enum"]
        for role in valid_roles:
            output = {"role": role, "confidence": 0.5, "rationale": f"test for {role}"}
            errors = validate_tool_output(ROLE_TOOL, output)
            assert errors == [], f"Role '{role}' should be valid"


class TestClusterOutputValidation:
    def test_valid_output(self):
        output = {
            "label": "JPM Banking Nexus",
            "description": "A cluster of entities connected through JPMorgan banking relationships.",
        }
        errors = validate_tool_output(CLUSTER_TOOL, output)
        assert errors == []

    def test_missing_label(self):
        output = {"description": "some text"}
        errors = validate_tool_output(CLUSTER_TOOL, output)
        assert len(errors) == 1
        assert "label" in errors[0]


class TestFinancialOutputValidation:
    def test_valid_output(self):
        output = {
            "transactions": [
                {
                    "from_entity": "A",
                    "to_entity": "B",
                    "amount": "$500,000",
                    "date": "2000-01-01",
                    "source_evidence": "edge-123",
                },
            ],
            "patterns": ["round-trip transfer detected"],
            "anomalies": ["large sudden transfer"],
        }
        errors = validate_tool_output(FINANCIAL_TOOL, output)
        assert errors == []

    def test_missing_required_arrays(self):
        output = {"transactions": []}
        errors = validate_tool_output(FINANCIAL_TOOL, output)
        assert len(errors) == 2
        assert any("patterns" in e for e in errors)
        assert any("anomalies" in e for e in errors)
