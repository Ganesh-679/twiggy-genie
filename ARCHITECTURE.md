# Twiggy Genie Architecture

## Overview

Twiggy Genie follows a modular architecture designed
to separate AI orchestration, commerce operations,
data persistence and safety enforcement.

## Target System Architecture

```mermaid
flowchart TD
    A[React Frontend] --> B[Genie AI Agent]
    B --> C[MCP Client]
    C --> D[Twiggy MCP Server]
    E[External MCP Clients] --> D
    D --> F[Commerce Services]
    F --> G[Guardrails]
    F --> H[(PostgreSQL)]
    B --> I[Tool Calling LLM]
```

## Backend Structure

| Module | Responsibility |
|---|---|
| api | HTTP endpoints |
| core | Configuration and security |
| database | Database connectivity |
| models | Database entities |
| schemas | Validation |
| services | Business logic |
| mcp_server | MCP tools |
| agent | AI orchestration |
| guardrails | Safety enforcement |
| tests | Automated testing |

## Design Decisions

### Python and FastAPI

FastAPI provides asynchronous request handling,
data validation and automatic OpenAPI documentation.

### Modular Backend

Separating responsibilities simplifies testing,
maintenance and future development.

### Planned Safety Enforcement

Critical ordering restrictions will be enforced
through backend validation, independently of
language model decisions.

### Trade-offs

A modular application reduces deployment complexity
while retaining separation between components.
Independent service scaling is deferred until needed.

## Current Implementation

- FastAPI application
- Application information endpoint
- Health endpoint
- Automated endpoint tests

The remaining architecture is planned for subsequent phases.