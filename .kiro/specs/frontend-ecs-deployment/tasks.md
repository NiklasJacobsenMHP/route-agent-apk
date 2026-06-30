# Implementation Plan: Frontend ECS Deployment

## Overview

Package the customer frontend into a Docker image served by nginx with an AgentCore proxy, then deploy to ECS Express Mode and verify the endpoint.

## Tasks

- [ ] 1. Create `frontend/nginx.conf.template`
  - Write the nginx server block that serves `customer.html` as the root index and proxies `POST /api/invoke` to `${AGENTCORE_ENDPOINT}/invocations`
  - Include `rewrite ^/api/invoke$ /invocations break;` to satisfy path rewriting
  - Add `proxy_set_header X-Agentcore-Local true;` header
  - Set `proxy_buffering off; proxy_read_timeout 120s;` for SSE support
  - The `${AGENTCORE_ENDPOINT}` placeholder is substituted by the official nginx Docker entrypoint at container startup — a missing variable causes a config syntax error and nginx refuses to start
  - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [ ] 2. Create `frontend/Dockerfile`
  - Stage 1 (`build`): `node:22-alpine`, copy `package.json` + `package-lock.json`, run `npm ci`, copy source, run `npm run build` (no `VITE_AGENT_ENDPOINT` — `agent.js` falls back to `/api/invoke`)
  - Stage 2 (`serve`): `nginx:1.27-alpine`, copy `/app/dist` to `/usr/share/nginx/html`, run `RUN rm /usr/share/nginx/html/index.html` to strip the debug entry, copy `nginx.conf.template` to `/etc/nginx/templates/default.conf.template`, expose port 80
  - No custom entrypoint needed — the official nginx image handles `envsubst` automatically
  - _Requirements: 1.1, 1.2, 1.3, 4.1_

- [ ] 3. Build image, push to ECR, and deploy with ECS Express Mode
  - Authenticate to ECR with `aws ecr get-login-password | docker login ...`
  - Create the `frontend-customer` ECR repository if it doesn't exist (idempotent `|| true`)
  - Build with `docker build -t $IMAGE_URI ./frontend` and push with `docker push $IMAGE_URI`
  - Deploy using `aws ecs create-express-gateway-service --container-image $IMAGE_URI --container-port 80 --health-check-path "/" --environment "AGENTCORE_ENDPOINT=$AGENTCORE_ENDPOINT"` and print `serviceEndpoint` from the JSON response
  - _Requirements: 3.1, 3.2, 3.3_

- [ ] 4. Smoke-test the deployed endpoint
  - `GET /` → expect HTTP 200 and `customer.html` content in the response body
  - `GET /index.html` → expect HTTP 404 (debug entry removed)
  - `POST /api/invoke` with a minimal JSON payload → expect the request to reach the AgentCore upstream (HTTP 200 or non-5xx from the proxy; verify `X-Agentcore-Local: true` was forwarded by checking upstream logs or a mock)
  - Commands use `curl -s -o /dev/null -w "%{http_code}"` against the ECS-assigned HTTPS URL
  - _Requirements: 1.2, 1.3, 2.1, 2.3_

## Notes

- Tasks are sequential — each step depends on the previous one
- `AGENTCORE_ENDPOINT` must be exported in the shell before running Task 3
- No property-based tests — all acceptance criteria are smoke/integration/example tests per the design's Testing Strategy section

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1"] },
    { "id": 1, "tasks": ["2"] },
    { "id": 2, "tasks": ["3"] },
    { "id": 3, "tasks": ["4"] }
  ]
}
```
