# Ethical Guidelines

This project handles sensitive legal documents involving serious crimes. These rules are non-negotiable.

## Citation Requirement

Every factual claim in the system must cite its source with:
- Document ID
- Page number
- Character start/end positions
- SHA256 hash of the source file
- Verbatim quote from the source

No unsourced claims. No inferred facts presented as established. If a relationship is inferred by AI, it must be labeled as such with a confidence score.

## Presumption of Innocence

The system tracks three distinct statuses for every entity:
- **Named in documents** - The person appears in a public document. This is a fact about the document, not an accusation.
- **Accused** - Formal legal accusations exist in the public record
- **Convicted** - A court has issued a conviction

These statuses are stored separately and displayed differently in the UI. Never conflate them.

## Redaction and Victim Protection

- Preserve all redactions exactly as they appear in source documents
- Never attempt to de-anonymize John/Jane Does, sealed names, or minor victims
- Entities identified as victims or minors get `status='redacted_victim'` and are hidden from public views
- The review_request table provides a mechanism for anyone to request removal

## AI Content Labeling

All AI-generated content must display:
- An `AI-GENERATED` label
- The confidence score
- A link to view the underlying evidence
- Whether it has been reviewed by a human (`reviewed_by_human` flag)

AI hypotheses are clearly labeled as hypotheses, not findings.

## Takedown Process

Anyone can submit a review request through the public form. Process:
1. Request received via `/api/review-request`
2. Admin reviews within 48 hours
3. If valid: entity status updated, content removed from public views
4. Requester notified of outcome

## Data Use Restrictions

- This data is for public accountability research only
- No LLM fine-tuning on this corpus
- `robots.txt` blocks AI crawlers (GPTBot, CCBot, anthropic-ai)
- Rate limiting prevents bulk scraping of AI endpoints

## Contributor Responsibilities

Contributors must:
- Follow these guidelines in all code, data processing, and content generation
- Report any ethical concerns to the maintainer immediately
- Not use this project to harass, threaten, or target individuals
- Treat the subject matter with appropriate gravity
