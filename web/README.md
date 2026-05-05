# Epstein Archive — Frontend

Next.js 14 App Router + TypeScript + Tailwind CSS + shadcn/ui.

## Setup

```bash
npm install
```

## Development

```bash
npm run dev          # starts on http://localhost:40926
```

## Build

```bash
npm run build
npm start            # production on :40926
```

## Testing

```bash
npm test             # vitest unit tests
npm run test:e2e     # playwright end-to-end
```

## Environment

- `NEXT_PUBLIC_API_URL` — backend API base URL (default: `http://127.0.0.1:59917`)
- Dev port: 40926

## Structure

```
app/            — Next.js App Router pages
components/     — shared React components
  ui/           — shadcn/ui primitives
lib/            — types, API client, Zustand store, utilities
__tests__/      — vitest unit tests
e2e/            — Playwright e2e tests
```
