# Requirements Document

## Introduction

Deploy the customer-facing frontend to AWS using ECS Express Mode. The container bundles the Vite-built static assets for `customer.html` behind an nginx server that also reverse-proxies `/api/invoke` to the AgentCore runtime endpoint. ECS Express Mode provides the HTTPS termination and public URL automatically.

## Glossary

- **Container**: The Docker image built from the frontend source, containing nginx and the compiled static assets.
- **nginx**: The web server inside the Container that serves static files and proxies API calls.
- **AGENTCORE_ENDPOINT**: A runtime environment variable holding the full HTTPS URL of the deployed AgentCore invocations endpoint.
- **ECS Express Mode**: The AWS ECS deployment mode that accepts a container image and returns a managed HTTPS endpoint.
- **Frontend Build**: The output of `npm run build` in the `frontend/` directory, producing static assets in `frontend/dist/`.

## Requirements

### Requirement 1 — Container Image

**User Story:** As a developer, I want a Docker image that packages the customer frontend, so that I can deploy it to ECS Express Mode without manual server setup.

#### Acceptance Criteria

1. THE Container SHALL include a `Dockerfile` that runs `npm run build` in the `frontend/` directory and copies the resulting `dist/` output into the nginx document root.
2. THE Container SHALL serve the static assets on port 80 using nginx.
3. THE Container SHALL exclude debug view assets (`index.html` and its associated JS/CSS chunks) from the image.

### Requirement 2 — nginx Proxy

**User Story:** As a developer, I want nginx to proxy `/api/invoke` to the AgentCore endpoint, so that the frontend JavaScript requires no build-time endpoint configuration.

#### Acceptance Criteria

1. WHEN a request arrives at `/api/invoke`, THE nginx SHALL forward the request to `$AGENTCORE_ENDPOINT/invocations`.
2. WHEN forwarding the request, THE nginx SHALL rewrite the path from `/api/invoke` to `/invocations`.
3. WHEN forwarding the request, THE nginx SHALL add the request header `X-Agentcore-Local: true`.
4. IF `AGENTCORE_ENDPOINT` is not set at container startup, THEN THE nginx SHALL fail to start and emit a configuration error.

### Requirement 3 — ECS Express Mode Deployment

**User Story:** As a developer, I want to deploy the Container to ECS Express Mode, so that a public HTTPS endpoint is available for customer use.

#### Acceptance Criteria

1. THE deployment script SHALL build and push the Container image to an Amazon ECR repository before deploying.
2. WHEN the ECS Express Mode deployment completes, THE deployment script SHALL print the assigned HTTPS endpoint URL.
3. THE deployment script SHALL accept `AGENTCORE_ENDPOINT` as an environment variable and pass it through to the running container.

### Requirement 4 — Frontend Agent Routing

**User Story:** As a developer, I want the frontend JavaScript to use the nginx proxy by default, so that no build-time environment variable is required for production.

#### Acceptance Criteria

1. THE Frontend Build SHALL be produced without `VITE_AGENT_ENDPOINT` set, so that `agent.js` falls back to the `/api/invoke` path handled by nginx.
