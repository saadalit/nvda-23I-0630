FROM python:3.12.12-slim
COPY .cache/mlflow-site/ /usr/local/lib/python3.12/site-packages/
WORKDIR /mlflow
CMD ["python", "-m", "mlflow", "server", "--host", "0.0.0.0", "--port", "5000", "--backend-store-uri", "sqlite:////mlflow/mlflow.db", "--artifacts-destination", "/mlflow/artifacts"]
