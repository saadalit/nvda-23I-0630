"""Temporary metrics fixture. No application or external data-lake calls."""
import json
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

root = Path(__file__).resolve().parents[1]
target = root / 'monitoring/targets/model.json'
original = target.read_text()
accuracy = 0.7
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-Type', 'text/plain; version=0.0.4')
        self.end_headers()
        self.wfile.write(f'model_accuracy {accuracy}\nrecords_processed_total 10\nretrain_count_total 0\ndistribution_drift_detected 0\nfeature_added 0\nfeature_removed 0\ndatalake_unavailable 0\nresponse_delay_seconds 0.1\n'.encode())
    def log_message(self, *args):
        pass
def query(expression):
    url = 'http://localhost:9090/api/v1/query?' + urllib.parse.urlencode({'query': expression})
    return json.load(urllib.request.urlopen(url, timeout=10))['data']['result']
def wait_for(expression, expected, seconds=100):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        data = query(expression)
        if bool(data) == expected:
            return
        time.sleep(2)
    raise AssertionError(f'Timed out: {expression}, expected presence={expected}')
server = ThreadingHTTPServer(('0.0.0.0', 18000), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    target.write_text(json.dumps([{'targets': ['host.docker.internal:18000'], 'labels': {'purpose': 'readiness'}}]))
    wait_for('model_accuracy{purpose="readiness"}', True)
    wait_for('ALERTS{alertname="LowAccuracy",alertstate="firing",purpose="readiness"}', True)
    accuracy = 0.9
    wait_for('model_accuracy{purpose="readiness"} >= 0.8', True)
    wait_for('ALERTS{alertname="LowAccuracy",alertstate="firing",purpose="readiness"}', False)
    print('PASS: temporary exporter scraped, LowAccuracy fired and recovered')
finally:
    target.write_text(original)
    server.shutdown()
