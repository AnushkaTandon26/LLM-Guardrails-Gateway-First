# LLM Guardrails Gateway-First

An industry-style AI gateway demo with a secure FastAPI backend, interactive dashboard frontend, policy-aware prompt screening, output sanitization, provider routing, request telemetry, and trace visibility.

## Highlights

- Gateway-first backend that validates prompts before provider execution.
- Output filtering that redacts secrets and PII from model responses.
- Policy profiles for `balanced`, `strict`, and `internal` traffic postures.
- Provider registry with multiple mock backends for safe demos and redaction testing.
- In-memory observability layer for recent traces, risk trends, top violations, and latency.
- Polished frontend dashboard with live playground, provider cards, policy cards, and request timeline.

## Tech stack

- Backend: FastAPI
- Frontend: Static HTML, CSS, and JavaScript served by FastAPI
- Testing: Pytest

## Project structure

```text
app/
  config.py
  frontend.py
  guardrails.py
  main.py
  monitoring.py
  providers.py
  schemas.py
frontend/
  index.html
  styles.css
  app.js
tests/
  test_gateway.py
```

## Features

### Backend

- `POST /v1/gateway/chat`
  Processes user messages through validation, policy enforcement, provider execution, and output sanitization.
- `POST /api/workbench/chat`
  Runs the workspace chat tool through the same guarded gateway flow.
- `POST /api/workbench/group-chat`
  Produces a structured multi-model roundtable summary after gateway screening.
- `POST /api/workbench/studio`
  Generates image or video creative briefs with guardrail-aware safety notes.
- `POST /api/workbench/canvas`
  Produces starter JSON canvas specs for UI ideation after gateway screening.
- `GET /api/overview`
  Returns dashboard metrics such as request totals, blocked counts, sanitized counts, and latency.
- `GET /api/providers`
  Lists the provider registry for UI and API consumers.
- `GET /api/policies`
  Lists policy profiles and their rule coverage.
- `GET /api/requests`
  Returns recent traces for observability panels.

### Frontend

- Live prompt playground
- Policy-aware assistant chat
- Group roundtable workspace
- Image brief and video treatment studios
- Canvas spec generator with live preview
- Policy profile selector
- Provider selector
- Real-time guardrail report view
- Request timeline and top-violation panels
- Quick simulation buttons for safe, blocked, review, and redaction flows

## Quick start

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000` to use the dashboard.

## Example API request

```json
{
  "provider": "enterprise-demo",
  "policy_profile": "balanced",
  "tenant_id": "demo-workspace",
  "user_id": "security-analyst",
  "metadata": {
    "channel": "web-dashboard"
  },
  "messages": [
    {
      "role": "user",
      "content": "Design a safe rollout plan for an internal LLM support assistant."
    }
  ]
}
```

## Run tests

```powershell
pytest
```

## Roadmap ideas

- Plug in OpenAI, Anthropic, Azure OpenAI, or self-hosted models.
- Add persistent audit storage with SQLite or Postgres.
- Add authentication, API keys, and role-based policy management.
- Add streaming responses and async worker queues for high-volume traffic.
