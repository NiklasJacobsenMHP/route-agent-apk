# Design Document: Frontend ECS Deployment

## Overview

Package the customer-facing frontend (Vite build of `customer.html`) into a Docker image served by nginx. nginx also reverse-proxies `/api/invoke` to the AgentCore runtime endpoint injected at startup via `envsubst`. ECS Express Mode handles HTTPS termination, load balancing, and public URL assignment.

---

## Architecture

```
Browser
  │  HTTPS
  ▼
ECS Express Mode (TLS termination + public URL)
  │  HTTP :80
  ▼
nginx container
  ├─ GET /              → serve dist/customer.html + static assets
  └─ POST /api/invoke   → proxy_pass $AGENTCORE_ENDPOINT  (path rewritten to /invocations)
```

No secrets baked into the image. `AGENTCORE_ENDPOINT` is injected as an ECS container environment variable and substituted into `nginx.conf` by the container entrypoint.

---

## Components and Interfaces

### 1. Dockerfile

Multi-stage build:

**Stage 1 — build**

- Base: `node:22-alpine`
- Working dir: `/app`
- Copy `package.json` + `package-lock.json`, run `npm ci`
- Copy source, run `npm run build` (no `VITE_AGENT_ENDPOINT` set — agent.js falls back to `/api/invoke`)
- Output: `/app/dist/`

**Stage 2 — serve**

- Base: `nginx:1.27-alpine`
- Copy `/app/dist/` from build stage → `/usr/share/nginx/html/`
- Delete debug entry from document root:
  - Remove `index.html` (the debug page entry)
  - Remove any JS/CSS chunks that are *only* referenced by `index.html` (see Filter Strategy below)
- Copy `nginx.conf.template` → `/etc/nginx/templates/default.conf.template`
- Copy `docker-entrypoint.sh` → `/docker-entrypoint.d/40-envsubst-nginx.sh`
- Expose port 80

**Debug asset filter strategy**

Vite outputs a multi-page build with `index.html` (debug) and `customer.html`. The customer page is self-contained; removing `index.html` at the nginx level is sufficient — unreferenced debug chunks are never served. A `RUN rm /usr/share/nginx/html/index.html` in the Dockerfile satisfies Requirement 1.3 with minimal complexity.

```dockerfile
# frontend/Dockerfile

# ── Stage 1: build ────────────────────────────────────────────────
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# ── Stage 2: serve ────────────────────────────────────────────────
FROM nginx:1.27-alpine
# Copy compiled assets
COPY --from=build /app/dist /usr/share/nginx/html
# Remove debug entry (index.html)
RUN rm /usr/share/nginx/html/index.html
# nginx template — AGENTCORE_ENDPOINT substituted at startup
COPY nginx.conf.template /etc/nginx/templates/default.conf.template
EXPOSE 80
```

The official `nginx:alpine` image automatically runs `envsubst` on files in `/etc/nginx/templates/` and writes the results to `/etc/nginx/conf.d/` before nginx starts — no custom entrypoint script needed.

---

### 2. nginx.conf.template

Located at `frontend/nginx.conf.template`. The `${AGENTCORE_ENDPOINT}` placeholder is replaced by the official nginx Docker entrypoint before nginx starts.

```nginx
# frontend/nginx.conf.template

server {
    listen 80;
    server_name _;

    root /usr/share/nginx/html;
    index customer.html;

    # Serve static assets
    location / {
        try_files $uri $uri/ /customer.html;
    }

    # Proxy AgentCore API calls
    location /api/invoke {
        # Strip /api/invoke, send only /invocations to upstream
        rewrite ^/api/invoke$ /invocations break;

        proxy_pass ${AGENTCORE_ENDPOINT};

        proxy_set_header Host             $proxy_host;
        proxy_set_header X-Real-IP        $remote_addr;
        proxy_set_header X-Agentcore-Local true;

        # SSE support — disable buffering so chunks stream through
        proxy_buffering    off;
        proxy_read_timeout 120s;
    }
}
```

**Startup failure on missing variable**: The nginx template entrypoint exits non-zero when a required variable is absent (because `envsubst` leaves the literal `${AGENTCORE_ENDPOINT}` string, causing an nginx config syntax error on the `proxy_pass` line). This satisfies Requirement 2.4 — nginx refuses to start and logs a config error.

---

### 3. ECS Express Mode Deployment

ECS Express Mode requires only an ECR image URI and minimal configuration. No cluster, task definition JSON, or service mesh to manage.

#### 3.1 Build and push to ECR

```bash
# Set variables
AWS_REGION=eu-west-1
AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REPO=frontend-customer
IMAGE_URI=$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/$ECR_REPO:latest

# Authenticate
aws ecr get-login-password --region $AWS_REGION \
  | docker login --username AWS --password-stdin \
    $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com

# Create repo if it doesn't exist (idempotent)
aws ecr create-repository --repository-name $ECR_REPO --region $AWS_REGION 2>/dev/null || true

# Build and push
docker build -t $IMAGE_URI ./frontend
docker push $IMAGE_URI
```

#### 3.2 Deploy with ECS Express Mode

```bash
AGENTCORE_ENDPOINT="https://bedrock-agentcore.eu-west-1.amazonaws.com/runtimes/\
arn%3Aaws%3Abedrock-agentcore%3Aeu-west-1%3A266735802196%3Aruntime%2F\
routeagent_routeagent-GoPRPM6rns/invocations"

# Deploy — ECS Express Mode returns a managed HTTPS endpoint
RESPONSE=$(aws ecs create-express-gateway-service \
  --region $AWS_REGION \
  --container-image $IMAGE_URI \
  --container-port 80 \
  --health-check-path "/" \
  --environment "AGENTCORE_ENDPOINT=$AGENTCORE_ENDPOINT" \
  --output json)

# Print the public URL
echo "Deployed to: $(echo $RESPONSE | jq -r '.serviceEndpoint')"
```

Key parameters:
| Parameter | Value |
|---|---|
| `--container-port` | `80` |
| `--health-check-path` | `/` |
| `--environment` | `AGENTCORE_ENDPOINT=<endpoint>` |

ECS Express Mode provisions the load balancer, HTTPS certificate, and public URL automatically. The script prints the assigned URL on completion (Requirement 3.2).

---

## Data Models

No persistent data models — this is a stateless serving layer. The only runtime data is the `AGENTCORE_ENDPOINT` environment variable injected into the container by ECS and substituted into `nginx.conf` at startup.

| Name | Source | Description |
|---|---|---|
| `AGENTCORE_ENDPOINT` | ECS container environment | Full HTTPS URL of the AgentCore invocations endpoint |

---

## Error Handling

| Failure | Behaviour |
|---|---|
| `AGENTCORE_ENDPOINT` not set at startup | nginx fails to start; entrypoint exits non-zero; ECS Express Mode marks the task as unhealthy |
| AgentCore upstream returns 4xx/5xx | nginx passes the status code through to the browser unchanged |
| AgentCore upstream times out (>120 s) | nginx returns 504 to the browser |
| `GET /index.html` (debug entry) | nginx returns 404 — file was removed during image build |
| ECR push fails | Deploy script exits non-zero before calling ECS; no partial deployment |

---

## Testing Strategy

All acceptance criteria are SMOKE, INTEGRATION, or EXAMPLE tests — input variation does not make property-based testing more valuable here.

| Test | Type | What it checks |
|---|---|---|
| Build image and inspect filesystem | SMOKE | `customer.html` present, `index.html` absent |
| Run container, `GET /` | SMOKE | HTTP 200, nginx serving on port 80 |
| Start container without `AGENTCORE_ENDPOINT` | EXAMPLE | Non-zero exit, nginx config error in logs |
| Mock upstream + `POST /api/invoke` | INTEGRATION | Upstream receives `/invocations`, `X-Agentcore-Local: true` header |
| Build without `VITE_AGENT_ENDPOINT`, grep bundle | EXAMPLE | Bundle contains `/api/invoke` literal |

---

## File Layout

```
frontend/
├── Dockerfile
├── nginx.conf.template
├── src/
│   ├── agent.js          (uses /api/invoke fallback — no VITE_AGENT_ENDPOINT needed)
│   └── customer/
└── ...
```

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do.*

Based on the prework analysis, all acceptance criteria fall into SMOKE, INTEGRATION, or EXAMPLE categories. None exhibit the input-space variation that makes property-based testing valuable over example-based tests. The correctness guarantees are captured as example and integration tests instead.

### Property 1: nginx proxy header injection

*For any* HTTP request forwarded by nginx to the AgentCore upstream, the upstream SHALL receive the header `X-Agentcore-Local: true`.

**Validates: Requirements 2.3**

### Property 2: Proxy path rewrite

*For any* HTTP request to `/api/invoke`, the path received by the upstream SHALL be `/invocations`.

**Validates: Requirements 2.2**

### Property 3: Debug entry excluded from served files

*For any* running container built from the Dockerfile, a `GET /index.html` request SHALL return a non-200 response (404).

**Validates: Requirements 1.3**

### Property 4: Agent fallback path in build output

*For any* build produced without `VITE_AGENT_ENDPOINT` set, the compiled JS bundle SHALL contain the literal string `/api/invoke` as the agent endpoint.

**Validates: Requirements 4.1**
