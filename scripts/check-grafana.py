import base64
import json
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parents[1]
values = dict(line.split('=', 1) for line in (root/'.env').read_text().splitlines() if '=' in line)
auth = base64.b64encode(('admin:'+values['GRAFANA_PASSWORD']).encode()).decode()
def get(path):
    req = urllib.request.Request('http://localhost:3000'+path, headers={'Authorization': 'Basic '+auth})
    return json.load(urllib.request.urlopen(req, timeout=15))
assert get('/api/datasources/uid/prometheus/health')['status'] == 'OK'
assert get('/api/dashboards/uid/mlops-activity')['dashboard']['title'] == 'MLOps activity readiness'
print('PASS: authenticated Grafana dashboard and datasource health after restart')
