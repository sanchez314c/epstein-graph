# Security Policy

## Reporting Vulnerabilities

Report security issues to jason@speedheathens.com. Do not open public issues for vulnerabilities.

Expected response time: 48 hours for acknowledgment, 7 days for initial assessment.

## Supported Versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |

## Data Security

This project processes publicly-released legal documents. Security considerations:

**What this project stores:**
- Publicly available court documents, government releases, and journalistic sources
- Entity/relationship data extracted from those documents
- AI-generated analysis and insights

**What this project does NOT store:**
- User data (no authentication, no user accounts for public access)
- Non-public documents
- Content that attempts to identify redacted individuals

## Rate Limiting

AI endpoints (/api/ask, /api/hypothesize) are rate-limited to 20 req/min per IP. All other endpoints: 60 req/min per IP.

## Admin Access

Admin endpoints require HTTP basic auth. Default credentials must be changed before any public deployment.

## Dependencies

Run `pip audit` and `npm audit` regularly. Report any dependency vulnerabilities through the process above.
