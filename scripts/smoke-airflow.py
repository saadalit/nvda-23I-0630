import json
import subprocess
import time
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
passwords = json.loads((root/'airflow/config/passwords.json').read_text())
for attempt in range(60):
    try:
        response = urllib.request.urlopen('http://localhost:8080/api/v2/monitor/health', timeout=5)
        if response.status == 200:
            break
    except Exception:
        time.sleep(2)
else:
    raise RuntimeError('Airflow API did not become ready')
request = urllib.request.Request('http://localhost:8080/auth/token', data=json.dumps({'username': 'admin', 'password': passwords['admin']}).encode(), headers={'Content-Type': 'application/json'})
token = json.load(urllib.request.urlopen(request, timeout=15))['access_token']
request = urllib.request.Request('http://localhost:8080/api/v2/dags', headers={'Authorization': f'Bearer {token}'})
assert urllib.request.urlopen(request, timeout=15).status == 200
dag = root/'airflow/dags/readiness_smoke.py'
dag.write_text('''from airflow.sdk import DAG, task
from datetime import datetime, timezone
with DAG("readiness_smoke", start_date=datetime(2026, 1, 1, tzinfo=timezone.utc), schedule=None, catchup=False) as dag:
    @task
    def infrastructure_check():
        assert 2 + 2 == 4
    infrastructure_check()
''')
try:
    subprocess.run(['docker', 'compose', '-f', 'compose.airflow.yml', 'exec', '-T', 'airflow', 'airflow', 'dags', 'test', 'readiness_smoke', '2026-12-04'], cwd=root, check=True)
finally:
    dag.unlink(missing_ok=True)
print('PASS: Airflow authenticated API and disposable DAG execution')
