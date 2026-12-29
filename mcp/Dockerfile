FROM python:3.14-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY selfoss_mcp/ selfoss_mcp/
RUN uv sync --frozen --no-dev --no-editable

FROM python:3.14-slim
# pip is unused at runtime, and its vendored packages trip CVE scanners.
RUN pip uninstall -y --root-user-action=ignore pip \
 && groupadd --system --gid 10001 mcp \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin mcp
WORKDIR /app
COPY --from=builder --chown=root:root /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH"
USER mcp
EXPOSE 8765
CMD ["selfoss-mcp", "--transport", "http", "--host", "0.0.0.0"]
