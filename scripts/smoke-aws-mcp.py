"""Verify MCP initialize/tools-list only. Never invoke AWS resource tools."""
import json
import os
import queue
import subprocess
import threading
import tomllib
from pathlib import Path

config = tomllib.loads(Path('/mnt/c/Users/HP/.codex/config.toml').read_text())['mcp_servers']['aws-mcp']
environment = os.environ.copy()
environment.update(config['env'])
environment['WSLENV'] = ':'.join(filter(None, [environment.get('WSLENV', ''), *config['env'].keys()]))
command = ['/mnt/c/Users/HP/.local/bin/uvx.exe', *config['args']]
process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment, text=True)
messages = queue.Queue()
errors = []
def read_stdout():
    for line in process.stdout:
        try:
            messages.put(json.loads(line))
        except json.JSONDecodeError:
            pass
    messages.put(None)
def read_stderr():
    errors.extend(process.stderr.readlines())
threading.Thread(target=read_stdout, daemon=True).start()
threading.Thread(target=read_stderr, daemon=True).start()
def send(message):
    process.stdin.write(json.dumps(message)+'\n')
    process.stdin.flush()
def response(identifier):
    while True:
        result = messages.get(timeout=100)
        if result is None:
            raise RuntimeError('AWS MCP proxy exited before responding')
        if result.get('id') == identifier:
            assert 'error' not in result, result.get('error')
            return result['result']
try:
    send({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-11-25', 'capabilities': {}, 'clientInfo': {'name': 'mlops-readiness', 'version': '1'}}})
    response(1)
    send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    send({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
    tools = response(2)['tools']
    assert tools
    print(f'PASS: AWS MCP initialized and listed {len(tools)} tools; no AWS resource tools invoked')
except Exception:
    print('MCP startup failed:', ''.join(errors)[-3000:])
    raise
finally:
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
