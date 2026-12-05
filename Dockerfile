ARG DEPENDENCY_CACHE_IMAGE=python:3.12.12-slim
FROM ${DEPENDENCY_CACHE_IMAGE} AS python-packages
FROM python:3.12.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /usr/local/bin/uv
COPY --from=python-packages /usr/local/bin/ /usr/local/bin/
COPY --from=python-packages /usr/local/lib/python3.12/site-packages/ /usr/local/lib/python3.12/site-packages/
COPY requirements-app.lock .
RUN (uv pip sync --system --offline requirements-app.lock || uv pip sync --system --no-cache requirements-app.lock) \
    && uv pip check --system
COPY --chown=65532:65532 src src
COPY --chown=65532:65532 tests tests
RUN install -d -o 65532 -g 65532 /evidence /mlflow && touch /evidence/.volume /mlflow/.volume && chown 65532:65532 /evidence/.volume /mlflow/.volume
ARG SOURCE_REVISION=working-tree
ENV CODE_REVISION=${SOURCE_REVISION}
USER 65532:65532
CMD ["python", "-m", "uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
