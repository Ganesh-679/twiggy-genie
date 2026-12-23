# Twiggy Genie

AI-powered conversational food ordering platform built
for India AI Open 2026 — AI Engineer Build Track.

## Overview

Twiggy Genie aims to enable users to discover restaurants,
manage carts, place orders and track deliveries through
natural language conversations using the Model Context
Protocol (MCP).

## Technology Stack

- Python 3.12
- FastAPI
- PostgreSQL (planned)
- React (planned)
- Tailwind CSS (planned)
- Official Python MCP SDK (planned)
- Tool-calling LLM (planned)

## Development Status

| Feature | Status |
|---|---|
| Backend foundation | Completed |
| Health check API | Completed |
| Automated endpoint tests | Completed |
| Database integration | Pending |
| Authentication | Pending |
| Commerce API | Pending |
| MCP server | Pending |
| AI agent | Pending |
| Guardrails | Pending |
| Frontend | Pending |
| Evaluations | Pending |
| Deployment | Pending |

## Local Setup

### Clone repository

```bash
git clone https://github.com/Ganesh-679/twiggy-genie.git
cd twiggy-genie
```

### Create virtual environment (Windows CMD)

```cmd
py -3.12 -m venv .venv
.venv\Scripts\activate
```

### Install dependencies

```cmd
python -m pip install -r backend\requirements.txt
```

### Start backend

```cmd
cd backend
python -m uvicorn app.main:app --reload
```

## Available Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | / | Application information |
| GET | /health | Application health |
| GET | /docs | Interactive API documentation |

## Running Tests

From the backend directory:

```cmd
python -m pytest -v
```

## Documentation

- [Architecture](ARCHITECTURE.md)
- [AI Usage Log](docs/AI_USAGE.md)

## Author

Ganesh

India AI Open 2026 — AI Engineer Build Track