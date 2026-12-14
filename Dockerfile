FROM ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 AS uv
FROM python:3.12.16-alpine@sha256:bc21b0346f531d55bcf3759f1f03df668fa0f0ba6bb1f5fa50f395f9dd680ea7 AS python

FROM python AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy
WORKDIR /build
COPY pyproject.toml uv.lock README.md LICENSE NOTICE THIRD_PARTY_NOTICES.md ./
COPY src/ src/
RUN uv sync --locked --no-default-groups --no-editable --no-managed-python

FROM python AS runtime
ENV PATH="/opt/venv/bin:${PATH}" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /opt/venv /opt/venv
COPY LICENSE NOTICE THIRD_PARTY_NOTICES.md /usr/share/doc/lukowski-project-memory/
RUN /usr/local/bin/python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.12/ensurepip
RUN python -c "import sqlite3; assert sqlite3.sqlite_version_info >= (3,54,1); sqlite3.connect(':memory:').execute('create virtual table probe using fts5(body)')"
RUN mkdir -m 700 /data && chown 10001:10001 /data
LABEL io.modelcontextprotocol.server.name="io.github.rogchris/lukowski-project-memory" \
      org.opencontainers.image.title="Lukowski Project Memory" \
      org.opencontainers.image.licenses="Apache-2.0" \
      org.opencontainers.image.source="https://github.com/rogchris/lukowski-project-memory"
USER 10001:10001
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s CMD ["python", "-m", "lukowski_project_memory.transports.health"]
ENTRYPOINT ["/opt/venv/bin/lukowski-project-memory"]
CMD ["--http"]
