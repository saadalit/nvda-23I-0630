import tempfile
import time
import urllib.request
from pathlib import Path
import mlflow

for attempt in range(60):
    try:
        urllib.request.urlopen('http://localhost:5000/health', timeout=5)
        break
    except Exception:
        time.sleep(2)
else:
    raise RuntimeError('MLflow did not recover after restart')
mlflow.set_tracking_uri('http://localhost:5000')
client = mlflow.MlflowClient()
run_id = Path('reports/mlflow-run-id').read_text().strip()
assert client.get_run(run_id).data.metrics['smoke_metric'] == 1
with tempfile.TemporaryDirectory() as target:
    artifact = client.download_artifacts(run_id, 'smoke.txt', target)
    assert Path(artifact).read_text() == 'disposable readiness artifact'
print('PASS: MLflow metadata and artifact persisted across restart')
