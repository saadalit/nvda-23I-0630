FROM python:3.12.12-slim
ARG CODE_REVISION=working-tree
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 CODE_REVISION=${CODE_REVISION} OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
WORKDIR /app
COPY requirements-app.lock .
RUN pip install --no-cache-dir -r requirements-app.lock && pip check
COPY --chown=65532:65532 src src
COPY --chown=65532:65532 tests tests
RUN install -d -o 65532 -g 65532 /evidence /mlflow && touch /evidence/.volume /mlflow/.volume && chown 65532:65532 /evidence/.volume /mlflow/.volume
ARG SOURCE_REVISION=working-tree
ENV CODE_REVISION=${SOURCE_REVISION}
USER 65532:65532
CMD ["python", "-m", "uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
