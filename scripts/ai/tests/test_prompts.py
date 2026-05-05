"""Tests for _prompts.py — verify all prompt templates are well-formed."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from scripts.ai._prompts import (
    ROLE_SYSTEM, ROLE_USER_TEMPLATE,
    NARRATIVE_SYSTEM, NARRATIVE_USER_TEMPLATE,
    CONTRADICTION_SYSTEM, CONTRADICTION_USER_TEMPLATE,
    GAP_SYSTEM, GAP_USER_TEMPLATE,
    CLUSTER_SYSTEM, CLUSTER_USER_TEMPLATE,
    FINANCIAL_SYSTEM, FINANCIAL_USER_TEMPLATE,
    EVENT_SUMMARY_SYSTEM, EVENT_SUMMARY_USER_TEMPLATE,
    ROLE_TOOL, CLUSTER_TOOL, FINANCIAL_TOOL, HYPOTHESIS_TOOL,
)


class TestPromptTemplates:
    """Every system prompt and user template must be non-empty strings."""

    SYSTEMS = [
        ("ROLE_SYSTEM", ROLE_SYSTEM),
        ("NARRATIVE_SYSTEM", NARRATIVE_SYSTEM),
        ("CONTRADICTION_SYSTEM", CONTRADICTION_SYSTEM),
        ("GAP_SYSTEM", GAP_SYSTEM),
        ("CLUSTER_SYSTEM", CLUSTER_SYSTEM),
        ("FINANCIAL_SYSTEM", FINANCIAL_SYSTEM),
        ("EVENT_SUMMARY_SYSTEM", EVENT_SUMMARY_SYSTEM),
    ]

    @pytest.mark.parametrize("name,prompt", SYSTEMS, ids=[s[0] for s in SYSTEMS])
    def test_system_prompts_non_empty(self, name, prompt):
        assert isinstance(prompt, str)
        assert len(prompt) > 100, f"{name} too short"
        assert "RULE" in prompt or "rule" in prompt, f"{name} missing rules"

    def test_role_user_template_format(self):
        result = ROLE_USER_TEMPLATE.format(
            entity_id="test-id",
            canonical_name="Test Person",
            mention_count=42,
            edge_list="  [edge-1] → Jane (traveled_with)",
        )
        assert "Test Person" in result
        assert "42" in result

    def test_narrative_user_template_format(self):
        result = NARRATIVE_USER_TEMPLATE.format(
            entity_id="test-id",
            canonical_name="Test Person",
            entity_type="person",
            evidence_list="  [^edge-1] 1999-01-01: → Jane",
        )
        assert "Test Person" in result
        assert "person" in result

    def test_gap_user_template_format(self):
        result = GAP_USER_TEMPLATE.format(
            entity_id="test-id",
            canonical_name="Test Person",
            timeline="  1999-01-01 [^edge-1]",
            gaps="  1999-01-01 → 2001-06-01 (881 days)",
        )
        assert "Test Person" in result

    def test_contradiction_user_template_format(self):
        result = CONTRADICTION_USER_TEMPLATE.format(
            topic="Test Topic",
            claims_list="  Claim A: ...",
        )
        assert "Test Topic" in result

    def test_cluster_user_template_format(self):
        result = CLUSTER_USER_TEMPLATE.format(
            member_list="  - Person A",
            edge_types="  traveled_with: 5 connections",
        )
        assert "Person A" in result

    def test_financial_user_template_format(self):
        result = FINANCIAL_USER_TEMPLATE.format(
            entity_list="  - Entity A",
            payment_edges="  [^edge-1] A → B",
            financial_claims="(none)",
        )
        assert "Entity A" in result

    def test_event_summary_user_template_format(self):
        result = EVENT_SUMMARY_USER_TEMPLATE.format(
            event_id="evt-1",
            event_date="2000-01-01",
            event_type="flight",
            title="Test Flight",
            participants="  - Person A",
            source_claims="  - claim-1",
        )
        assert "Test Flight" in result


class TestToolDefinitions:
    """Verify all tool definitions have valid JSON Schema."""

    TOOLS = [
        ("ROLE_TOOL", ROLE_TOOL, "classify_role"),
        ("CLUSTER_TOOL", CLUSTER_TOOL, "label_community"),
        ("FINANCIAL_TOOL", FINANCIAL_TOOL, "extract_financial_flows"),
        ("HYPOTHESIS_TOOL", HYPOTHESIS_TOOL, "generate_hypotheses"),
    ]

    @pytest.mark.parametrize("name,tool,expected_name", TOOLS, ids=[t[0] for t in TOOLS])
    def test_tool_has_name_and_schema(self, name, tool, expected_name):
        assert tool["name"] == expected_name
        assert "input_schema" in tool
        schema = tool["input_schema"]
        assert schema["type"] == "object"
        assert "properties" in schema
        assert "required" in schema

    def test_role_tool_valid_roles(self):
        role_enum = ROLE_TOOL["input_schema"]["properties"]["role"]["enum"]
        expected = [
            "enabler", "facilitator", "victim", "associate",
            "investigator", "public_figure", "shell_owner",
            "attorney", "staff", "unknown",
        ]
        assert role_enum == expected

    def test_role_tool_required_fields(self):
        assert ROLE_TOOL["input_schema"]["required"] == ["role", "confidence", "rationale"]

    def test_cluster_tool_required_fields(self):
        assert CLUSTER_TOOL["input_schema"]["required"] == ["label", "description"]

    def test_financial_tool_required_fields(self):
        assert "transactions" in FINANCIAL_TOOL["input_schema"]["required"]
        assert "patterns" in FINANCIAL_TOOL["input_schema"]["required"]
        assert "anomalies" in FINANCIAL_TOOL["input_schema"]["required"]

    def test_hypothesis_tool_plausibility_enum(self):
        hyp_props = HYPOTHESIS_TOOL["input_schema"]["properties"]["hypotheses"]["items"]["properties"]
        plaus = hyp_props["plausibility"]["enum"]
        assert plaus == ["weak", "medium", "strong"]
