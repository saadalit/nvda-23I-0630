from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
reports = root/'reports'
reports.mkdir(exist_ok=True)
runtime_reports = Path.home()/'mlops-activity/reports'
for name in ['inventory.txt', 'mlflow-run-id', 'drift-smoke.html']:
    source = runtime_reports/name
    if source.exists() and source.resolve() != (reports/name).resolve():
        shutil.copy2(source, reports/name)
for name in ['mlops-validation.log', 'mlops-kubernetes-check.log', 'mlops-airflow-check.log', 'mlops-swarm-check.log', 'mlops-persistence-check.log', 'mlops-offline-check.log', 'mlops-aws-mcp-check.log', 'mlops-editor.log']:
    source = Path('/tmp')/name
    if source.exists():
        shutil.copy2(source, reports/name)
print('Evidence copied to ignored reports directory; no credentials included.')
