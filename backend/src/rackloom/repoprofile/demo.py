"""Dépôts d'exemple de la démonstration (lecture simulée, badge « Simulé »).

Ils servent à montrer la lecture sans accès à GitHub. Aucun nom d'hôte réel : `*.demo.invalid`.
"""

from __future__ import annotations

REPOS: dict[str, dict[str, object]] = {
    "vitrine-node": {
        "title": "Exemple : site vitrine Node.js",
        "files": [
            {
                "path": "Dockerfile",
                "content": (
                    "FROM node:20-alpine AS build\n"
                    "WORKDIR /app\n"
                    "COPY package*.json ./\n"
                    "RUN npm ci\n"
                    "COPY . .\n"
                    "RUN npm run build\n"
                    "\n"
                    "FROM node:20-alpine\n"
                    "WORKDIR /app\n"
                    "COPY --from=build /app .\n"
                    "USER node\n"
                    "EXPOSE 3000\n"
                    "HEALTHCHECK --interval=30s CMD wget -qO- http://localhost:3000/healthz || exit 1\n"
                    'CMD ["npm", "start"]\n'
                ),
            },
            {
                "path": "compose.yaml",
                "content": (
                    "services:\n"
                    "  web:\n"
                    "    build: .\n"
                    "    ports:\n"
                    '      - "3000:3000"\n'
                    "    environment:\n"
                    "      NODE_ENV: production\n"
                    "      DATABASE_URL: postgres://vitrine@db/vitrine\n"
                    "      SESSION_SECRET: change-me\n"
                    "    volumes:\n"
                    "      - uploads:/app/uploads\n"
                    "  db:\n"
                    "    image: postgres:16\n"
                    "  cache:\n"
                    "    image: redis:7\n"
                    "volumes:\n"
                    "  uploads: {}\n"
                ),
            },
            {
                "path": ".env.example",
                "content": (
                    "# Copier en .env pour le poste de développement\n"
                    "NODE_ENV=development\n"
                    "LOG_LEVEL=info\n"
                    "PUBLIC_BASE_URL=https://vitrine.demo.invalid\n"
                    "SMTP_PASSWORD=\n"
                ),
            },
            {
                "path": "package.json",
                "content": (
                    "{\n"
                    '  "name": "vitrine",\n'
                    '  "private": true,\n'
                    '  "dependencies": {\n'
                    '    "next": "15.1.0",\n'
                    '    "pg": "8.13.1",\n'
                    '    "ioredis": "5.4.2",\n'
                    '    "nodemailer": "6.9.16"\n'
                    "  }\n"
                    "}\n"
                ),
            },
        ],
    },
    "api-python": {
        "title": "Exemple : API Python avec réglages refusés",
        "files": [
            {
                "path": "Dockerfile",
                "content": (
                    "FROM python:3.12-slim\n"
                    "WORKDIR /srv\n"
                    "COPY . .\n"
                    "RUN pip install --no-cache-dir .\n"
                    "VOLUME /var/lib/api/exports\n"
                    "EXPOSE 8000\n"
                    "HEALTHCHECK CMD curl -fsS http://localhost:8000/health/ready || exit 1\n"
                    'CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]\n'
                ),
            },
            {
                "path": "compose.yaml",
                "content": (
                    "services:\n"
                    "  api:\n"
                    "    build: .\n"
                    "    privileged: true\n"
                    "    network_mode: host\n"
                    "    environment:\n"
                    "      - EXPORT_FORMAT=csv\n"
                    "      - API_TOKEN\n"
                    "    volumes:\n"
                    "      - /var/run/docker.sock:/var/run/docker.sock\n"
                    "      - exports:/var/lib/api/exports\n"
                    "  queue:\n"
                    "    image: rabbitmq:3-management\n"
                ),
            },
            {
                "path": ".env.example",
                "content": "EXPORT_FORMAT=csv\nAPI_TOKEN=\nANSIBLE_HOST_KEY_CHECKING=False\n",
            },
            {
                "path": "pyproject.toml",
                "content": (
                    "[project]\n"
                    'name = "api"\n'
                    'version = "0.3.0"\n'
                    "dependencies = [\n"
                    '  "fastapi>=0.115",\n'
                    '  "uvicorn[standard]>=0.32",\n'
                    '  "asyncpg>=0.30",\n'
                    '  "pika>=1.3",\n'
                    '  "boto3>=1.35",\n'
                    "]\n"
                ),
            },
        ],
    },
}
