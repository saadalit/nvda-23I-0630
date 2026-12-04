import tomllib
from pathlib import Path
path = Path('/mnt/c/Users/HP/.codex/config.toml')
config = tomllib.loads(path.read_text())
assert config['mcp_servers']['aws-mcp']['env']['AWS_MCP_PROXY_PROFILES'] == 'mlops-activity'
assert config['mcp_servers']['aws-mcp']['command'] == 'uvx'
assert (Path(__file__).resolve().parents[1]/'AGENTS.md').read_text().count('<!-- BEGIN AWS Agent Toolkit rules -->') == 1
print('PASS: AWS MCP named profile and idempotent project rules')
