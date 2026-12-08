# AI Cloud Architect

> **Describe your app. Get a production-ready cloud architecture in minutes.**

Enter an application description and AI Cloud Architect produces three AWS architecture options, a recommendation, a Mermaid diagram, and cost, security, and scalability analysis.

## Screenshots

1. **Requirements form**

![Requirements form](screenshots/01-requirements-form.png)

2. **Example loaded**

![Example loaded](screenshots/02-example-loaded.png)

3. **Generating architecture options**

![Generating](screenshots/03-generating.png)

4. **Architecture options comparison**

![Options comparison](screenshots/04-options-comparison.png)

5. **Option details**

![Option details](screenshots/05-option-details.png)

6. **Architecture diagram**

![Architecture diagram](screenshots/06-architecture-diagram.png)

7. **Cost analysis**

![Cost analysis](screenshots/07-cost-analysis.png)

8. **Security analysis**

![Security analysis](screenshots/08-security-analysis.png)

9. **Scalability analysis**

![Scalability analysis](screenshots/09-scalability-analysis.png)

10. **AI Architect chat**

![AI Architect chat](screenshots/10-architect-chat.png)

## Features

- Plain-English requirements and example prompts
- Constraint extraction and assumption review
- Three AWS architecture options with recommendations
- Server-validated Mermaid diagrams
- Cost, security, and scalability analysis
- Architect chat with proposed changes
- Markdown, Mermaid, and JSON export

## Tech stack

Next.js 16, React 19, TypeScript, Tailwind CSS 4, FastAPI, Pydantic, OpenAI-compatible OpenRouter or Google Gemini, and Docker Compose.

## Quickstart

### Docker

```bash
docker compose up --build
```

Open http://localhost:3000. The default stub mode needs no API key.

### Local

Backend:

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt pytest httpx
.venv/bin/uvicorn app.main:app --reload --port 8000 --app-dir backend
```

Frontend in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

## Live LLM mode

Copy `.env.example` to `.env`, set `ARCHITECT_MODE=live`, and add `OPENROUTER_API_KEY` or `GEMINI_API_KEY`. Restart the backend. API status is available at http://localhost:8000/api/health.

See [prd.md](./prd.md), [srs_specification.md](./srs_specification.md), and [contract/openapi.yaml](./contract/openapi.yaml) for details.
