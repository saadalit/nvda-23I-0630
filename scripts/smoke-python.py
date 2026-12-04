"""Disposable infrastructure checks; never calls the assignment data lake."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import scipy
import pyarrow
import fastapi
import uvicorn
import pydantic
import httpx
import requests
import prometheus_client
import pytest
import joblib
from sklearn.datasets import load_iris
from sklearn.linear_model import LogisticRegression
from fastapi.testclient import TestClient
import mlflow

x, y = load_iris(return_X_y=True)
assert LogisticRegression(max_iter=300).fit(x,y).predict(x[:2]).shape == (2,)
app = fastapi.FastAPI()
@app.get('/health')
def health():
    return {'ok': True}
assert TestClient(app).get('/health').json() == {'ok': True}
mlflow.set_tracking_uri('http://localhost:5000')
mlflow.set_experiment('readiness-smoke')
with mlflow.start_run() as run:
    mlflow.log_param('purpose', 'infrastructure-only')
    mlflow.log_metric('smoke_metric', 1)
    mlflow.log_text('disposable readiness artifact', 'smoke.txt')
    Path('reports').mkdir(exist_ok=True)
    Path('reports/mlflow-run-id').write_text(run.info.run_id)
assert mlflow.MlflowClient().get_run(run.info.run_id).data.metrics['smoke_metric'] == 1
with tempfile.TemporaryDirectory(prefix='mlops-dvc-') as tmp:
    root = Path(tmp)
    repo, remote = root/'repo', root/'remote'
    repo.mkdir(); remote.mkdir()
    def cmd(*args):
        subprocess.run(args, cwd=repo, check=True, stdout=subprocess.DEVNULL)
    cmd('git','init','-q')
    cmd('dvc','init','-q')
    cmd('dvc','remote','add','-d','local',str(remote))
    (repo/'data.txt').write_text('readiness')
    cmd('dvc','add','data.txt')
    cmd('dvc','push')
    (repo/'data.txt').unlink()
    import shutil
    shutil.rmtree(repo/'.dvc/cache')
    cmd('dvc','pull')
    assert (repo/'data.txt').read_text() == 'readiness'
print('PASS: Python ML/API imports, MLflow run/artifact, DVC remote restoration')
