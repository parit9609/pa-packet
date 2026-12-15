# The app, Claude's MCP server and Claude Code in one image. docker-compose.yml runs it beside Postgres and the
# FHIR server. Synthetic data only.
FROM python:3.12-slim-trixie

# postgresql-client: pg_dump and pg_restore 17 for backups, the same major version as the db service.
# nodejs, npm: Claude Code, pinned. It drafts packets on your Claude plan (CLAUDE_CODE_OAUTH_TOKEN), never an API key.
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client nodejs npm \
    && npm install -g @anthropic-ai/claude-code@2.1.296 \
    && npm cache clean --force && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# the repo's .mcp.json points at the Windows venv; in here the server runs on this image's Python
RUN printf '{"mcpServers": {"pa-packet": {"command": "python", "args": ["-m", "pa_packet.mcp_server"]}}}\n' > .mcp.json \
    && useradd --create-home app && mkdir -p output && chown app output
USER app

EXPOSE 8000
CMD ["python", "-m", "pa_packet.web", "--host", "0.0.0.0"]
