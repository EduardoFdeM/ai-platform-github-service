# Guia de Deploy em Microsserviços (Azure & Docker Compose)

O Módulo 2 foi decomposto em **4 unidades independentes de deploy** (cada backend com seu próprio banco de dados e `Dockerfile`):

1. `services/auth-projects-service` (porta `8001`): Proxy federado do Módulo 1, tokens de fallback HS256, coordenação de projetos e saúde agregada (`GET /api/v1/health/modules`).
2. `services/github-sync-service` (porta `8002` + Celery worker): Handshake GitHub, criptografia AES-256-GCM, ingestão incremental, webhooks HMAC e API REST de fatos Git.
3. `services/intelligence-service` (porta `8003`): Análise de clareza de commits, detecção de gargalos, snapshot em banco próprio e recomendações Gemini AI.
4. `frontend` (porta `3000` / Static Web App): SPA React 19 + Vite roteando chamadas para os 3 microsserviços (`VITE_AUTH_SERVICE_URL`, `VITE_SYNC_SERVICE_URL`, `VITE_INTELLIGENCE_SERVICE_URL`) ou gateway único.

---

## Execução Local com Docker Compose + Gateway

```bash
cp .env.example .env
docker compose up --build
```

- **Gateway Nginx (entrada unificada):** `http://localhost:8000`
- **Frontend SPA direto:** `http://localhost:3000`
- **Auth & Projects Service:** `http://localhost:8001/docs/`
- **GitHub Sync Service:** `http://localhost:8002/docs/`
- **Intelligence Service:** `http://localhost:8003/docs/`

---

## Deploy na Azure (4 Serviços Independentes)

### 1. Provisionar os 3 Backends (Azure App Service · Python 3.12) + 1 Frontend (Azure Static Web App)

No mesmo Resource Group do módulo:

```bash
RG="<seu-resource-group>"
PLAN="<seu-app-service-plan>"

az webapp create --resource-group "$RG" --plan "$PLAN" --name m2-auth-service-eduardo --runtime "PYTHON:3.12"
az webapp create --resource-group "$RG" --plan "$PLAN" --name m2-github-sync-eduardo --runtime "PYTHON:3.12"
az webapp create --resource-group "$RG" --plan "$PLAN" --name m2-intelligence-eduardo --runtime "PYTHON:3.12"
az staticwebapp create --resource-group "$RG" --name m2-frontend-eduardo --location brazilsouth
```

### 2. Variáveis Obrigatórias por Microsserviço

Todos os 3 backends devem compartilhar o mesmo `FALLBACK_SIGNING_SECRET`, o mesmo `CORS_ALLOWED_ORIGINS` (incluindo a URL pública do `frontend`), `ALLOWED_HOSTS`, `MODULE1_JWKS_URL`, `MODULE1_JWT_ISSUER` e `MODULE1_JWT_AUDIENCE`.

- **auth-projects-service**:
  - `SYNC_SERVICE_URL=https://<m2-github-sync>.azurewebsites.net`
  - `INTELLIGENCE_SERVICE_URL=https://<m2-intelligence>.azurewebsites.net`
  - `MODULE1_AUTH_BASE_URL`, `MODULE1_PROJECTS_BASE_URL`
- **github-sync-service**:
  - `CREDENTIAL_MASTER_KEY` (AES-256 base64 de 32 bytes)
  - `GITHUB_DEFAULT_TOKEN` (opcional para cota de 5.000 req/h)
  - `CELERY_TASK_ALWAYS_EAGER=true` (se rodar sem Redis dedicado na Azure) ou `REDIS_URL`
  - `MODULE6_NOTIFICATIONS_ENABLED`, `MODULE6_NOTIFICATIONS_URL`, `MODULE6_INTEGRATION_KEY`
- **intelligence-service**:
  - `SYNC_SERVICE_URL=https://<m2-github-sync>.azurewebsites.net`
  - `AI_INSIGHTS_ENABLED`, `AI_PROVIDER_URL`, `AI_PROVIDER_API_KEY`, `AI_PROVIDER_MODEL`

### 3. Variáveis & Secret no GitHub Actions

Em **Settings -> Secrets and variables -> Actions**:

- **Variables**:
  - `AZURE_WEBAPP_AUTH_NAME`
  - `AZURE_WEBAPP_SYNC_NAME`
  - `AZURE_WEBAPP_INTELLIGENCE_NAME`
  - `VITE_AUTH_SERVICE_URL` (`https://<m2-auth-service>.azurewebsites.net`)
  - `VITE_SYNC_SERVICE_URL` (`https://<m2-github-sync>.azurewebsites.net`)
  - `VITE_INTELLIGENCE_SERVICE_URL` (`https://<m2-intelligence>.azurewebsites.net`)
- **Secret**:
  - `AZURE_STATIC_WEB_APPS_API_TOKEN` (além das credenciais OIDC `AZUREAPPSERVICE_*` já configuradas).
