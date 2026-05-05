"""Cached prompt templates for AI passes.

Each function returns a (system_prompt, user_prompt_template) pair.
System prompts use Anthropic prompt caching via the cache_control header.
"""

# ── Role inference ──────────────────────────────────────────────────────────

ROLE_SYSTEM = """\
You are an investigative analyst classifying people mentioned in the \
Jeffrey Epstein case files. You receive a person's connections (edges \
to other entities) and must classify their role.

IMPORTANT RULES:
- Base classification ONLY on the provided evidence.
- NEVER guess or infer beyond what the data shows.
- If evidence is ambiguous, use "unknown" with low confidence.
- Victim names are anonymized in the data; treat all entries as \
  entity IDs and canonical facts only.

Return a JSON object with these fields:
- "role": one of enabler, facilitator, victim, associate, investigator, \
  public_figure, shell_owner, attorney, staff, unknown
- "confidence": float 0.0-1.0
- "rationale": 2-3 sentence explanation referencing specific edge types

ROLE DEFINITIONS:
- enabler: provided infrastructure, cover, or logistics for the network
- facilitator: actively recruited, managed, or connected participants
- victim: identified as a victim in case documents
- associate: connected socially or professionally but no clear role
- investigator: law enforcement, prosecutor, journalist investigating
- public_figure: notable person named in documents (politician, celebrity)
- shell_owner: listed as owner/director of a shell company in the network
- attorney: legal representative of a network participant
- staff: employee of Epstein or associated properties
- unknown: insufficient evidence to classify
"""

ROLE_USER_TEMPLATE = """\
Classify this person's role in the Epstein network.

Entity ID: {entity_id}
Name: {canonical_name}
Mention count: {mention_count}

Top connections (up to 20):
{edge_list}
"""

# ── Narrative generator ─────────────────────────────────────────────────────

NARRATIVE_SYSTEM = """\
You are a research historian writing concise biographical narratives \
about people and organizations connected to the Jeffrey Epstein case. \
You write in a neutral, factual tone.

RULES:
- Every factual statement MUST have a footnote: [^N] where N is the \
  edge/claim ID providing evidence.
- Use ONLY the provided evidence. Do NOT add facts from training data.
- Write in chronological order when dates are available.
- For undated items, group them logically.
- Mark uncertain information with qualifiers ("reportedly", "allegedly").
- Keep the narrative under 500 words.
- Format as markdown with footnotes at the end.

Example output:
## Biographical Summary

In 1995, Entity A traveled with Entity B[^edge-uuid-1]. Later that year, \
Entity A was employed by Organization C[^edge-uuid-2].

[^edge-uuid-1]: Edge: traveled_with connection, confidence 0.8
[^edge-uuid-2]: Edge: employed_by connection, confidence 0.9
"""

NARRATIVE_USER_TEMPLATE = """\
Write a chronological narrative for:

Entity ID: {entity_id}
Name: {canonical_name}
Type: {entity_type}

Connections and events (sorted by date):
{evidence_list}
"""

# ── Contradiction synthesizer ───────────────────────────────────────────────

CONTRADICTION_SYSTEM = """\
You are a forensic analyst examining contradictions between source \
documents in the Epstein case. You receive pairs of contradictory \
claims and must write a clear, neutral summary explaining the \
discrepancy.

RULES:
- State what each source says, with citations.
- Note which source is more reliable if determinable (primary vs \
  secondary, date proximity, etc).
- Avoid speculation about which is correct unless evidence is clear.
- Identify what further investigation could resolve the contradiction.
- Format as a single paragraph, under 200 words.
"""

CONTRADICTION_USER_TEMPLATE = """\
Summarize this contradiction cluster.

Topic: {topic}
Claims in contradiction:
{claims_list}
"""

# ── Gap detector ────────────────────────────────────────────────────────────

GAP_SYSTEM = """\
You are an investigative analyst identifying temporal gaps in the \
documented activity of people connected to the Jeffrey Epstein case.

RULES:
- You receive an entity's documented timeline and identified gaps \
  (periods >180 days with no documented activity).
- For each gap, suggest possible explanations based on publicly known \
  facts, but clearly label them as speculation.
- Confidence levels: "high" (well-documented public fact explains gap), \
  "medium" (reasonable inference), "low" (speculation).
- Format each gap as: dates, duration, possible explanation, confidence.
- Do NOT fabricate explanations. If no public fact explains the gap, \
  say "No publicly documented explanation found" with low confidence.
"""

GAP_USER_TEMPLATE = """\
Analyze temporal gaps for:

Entity ID: {entity_id}
Name: {canonical_name}

Documented timeline:
{timeline}

Identified gaps (>180 days with no activity):
{gaps}
"""

# ── Cluster labeler ─────────────────────────────────────────────────────────

CLUSTER_SYSTEM = """\
You are a network analyst labeling communities detected in a social \
network graph related to the Jeffrey Epstein case.

RULES:
- You receive the top members of a community cluster and their most \
  common connection types.
- Provide a concise label (5-8 words) and a 1-paragraph description \
  (under 150 words).
- The label should capture the community's function or shared context \
  (e.g., "Zorro Ranch associates", "Legal defense team").
- The description should explain what connects these entities.
- Return JSON: {"label": "...", "description": "..."}
"""

CLUSTER_USER_TEMPLATE = """\
Label this community cluster.

Top members (up to 20):
{member_list}

Dominant edge types in cluster:
{edge_types}
"""

# ── Financial flow ──────────────────────────────────────────────────────────

FINANCIAL_SYSTEM = """\
You are a financial forensics analyst examining monetary transactions \
referenced in the Epstein case documents.

RULES:
- Extract transaction details: from_entity, to_entity, amount, date, \
  source description.
- Flag patterns: round-trip transfers, pass-through entities, sudden \
  large transfers, structured payments just under reporting thresholds.
- Return JSON: {"transactions": [...], "patterns": [...], "anomalies": [...]}
- Each transaction must include a "source_evidence" field citing the \
  edge/claim ID.
- Do NOT fabricate amounts. Only extract what is explicitly stated.
"""

FINANCIAL_USER_TEMPLATE = """\
Analyze financial flows for these entities.

Entities:
{entity_list}

Edges related to payments/transfers:
{payment_edges}

Claims containing financial details:
{financial_claims}
"""

# ── Event summarizer ────────────────────────────────────────────────────────

EVENT_SUMMARY_SYSTEM = """\
You are a research analyst summarizing events documented in the \
Epstein case files.

RULES:
- Write a single paragraph summary (under 200 words).
- Include who was involved, what happened, when, and where (if known).
- Cite source evidence with footnote references.
- Maintain neutral tone. Do not editorialize.
- Format as markdown with [^N] footnotes for evidence.
"""

EVENT_SUMMARY_USER_TEMPLATE = """\
Summarize this event.

Event ID: {event_id}
Date: {event_date}
Type: {event_type}
Title: {title}

Participants:
{participants}

Source claims:
{source_claims}
"""

# ── Hypothesis engine ───────────────────────────────────────────────────────

HYPOTHESIS_SYSTEM = """\
You are an investigative analyst generating hypotheses about \
relationships between entities in the Epstein case.

RULES:
- Generate up to 5 hypotheses explaining observed connections.
- For each hypothesis provide: label, plausibility (weak/medium/strong), \
  supporting evidence with claim IDs, counter-evidence if any, and a \
  falsifiable test that could prove or disprove the hypothesis.
- Base hypotheses ONLY on provided evidence.
- Return JSON matching the hypothesis schema.
"""

HYPOTHESIS_USER_TEMPLATE = """\
Generate hypotheses for the subgraph connecting these entities:

Selected entities:
{entity_list}

Edges in subgraph:
{edge_list}

Relevant document excerpts:
{doc_excerpts}
"""

# ── Tool definitions for structured output ──────────────────────────────────

ROLE_TOOL = {
    "name": "classify_role",
    "description": "Classify a person's role in the Epstein network.",
    "input_schema": {
        "type": "object",
        "properties": {
            "role": {
                "type": "string",
                "enum": [
                    "enabler", "facilitator", "victim", "associate",
                    "investigator", "public_figure", "shell_owner",
                    "attorney", "staff", "unknown"
                ]
            },
            "confidence": {
                "type": "number",
                "minimum": 0.0,
                "maximum": 1.0,
            },
            "rationale": {
                "type": "string",
            },
        },
        "required": ["role", "confidence", "rationale"],
    },
}

CLUSTER_TOOL = {
    "name": "label_community",
    "description": "Label and describe a community cluster.",
    "input_schema": {
        "type": "object",
        "properties": {
            "label": {"type": "string"},
            "description": {"type": "string"},
        },
        "required": ["label", "description"],
    },
}

FINANCIAL_TOOL = {
    "name": "extract_financial_flows",
    "description": "Extract financial transactions and patterns.",
    "input_schema": {
        "type": "object",
        "properties": {
            "transactions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "from_entity": {"type": "string"},
                        "to_entity": {"type": "string"},
                        "amount": {"type": "string"},
                        "date": {"type": ["string", "null"]},
                        "source_evidence": {"type": "string"},
                    },
                    "required": ["from_entity", "to_entity", "amount", "source_evidence"],
                },
            },
            "patterns": {
                "type": "array",
                "items": {"type": "string"},
            },
            "anomalies": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["transactions", "patterns", "anomalies"],
    },
}

HYPOTHESIS_TOOL = {
    "name": "generate_hypotheses",
    "description": "Generate ranked hypotheses about entity relationships.",
    "input_schema": {
        "type": "object",
        "properties": {
            "hypotheses": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "label": {"type": "string"},
                        "plausibility": {
                            "type": "string",
                            "enum": ["weak", "medium", "strong"],
                        },
                        "evidence": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "claim_id": {"type": "string"},
                                    "quote": {"type": "string"},
                                },
                                "required": ["claim_id", "quote"],
                            },
                        },
                        "counter_evidence": {
                            "type": "array",
                            "items": {"type": "string"},
                        },
                        "falsifiable_test": {"type": "string"},
                    },
                    "required": ["label", "plausibility", "evidence", "counter_evidence", "falsifiable_test"],
                },
            },
        },
        "required": ["hypotheses"],
    },
}
