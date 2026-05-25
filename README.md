# agent-health-monitor-py

Register and run named health checks for agent systems. Aggregates results into an overall health status.

## Install

```bash
pip install agent-health-monitor-py
```

## Usage

```python
from agent_health_monitor import HealthMonitor, CheckResult, HealthStatus

monitor = HealthMonitor()

@monitor.check("api_reachable")
def check_api():
    import requests
    resp = requests.get("https://api.example.com/health", timeout=2)
    return resp.ok  # True → OK, False → FAIL

@monitor.check("memory_ok")
def check_memory():
    import psutil
    pct = psutil.virtual_memory().percent / 100
    if pct > 0.9:
        return CheckResult("memory_ok", HealthStatus.FAIL, f"Memory {pct:.0%}")
    if pct > 0.8:
        return CheckResult("memory_ok", HealthStatus.WARN, f"Memory {pct:.0%}")
    return True

# String return → OK with message
@monitor.check("version")
def check_version():
    return "v1.2.3"

# Run all checks
report = monitor.run()
print(report.overall)   # HealthStatus.OK / WARN / FAIL / UNKNOWN
print(report.ok)        # bool shortcut
print(report.summary()) # {"api_reachable": "ok", "memory_ok": "warn", ...}

# Run specific checks
report = monitor.run(names=["api_reachable"])

# Single check
result = monitor.run_one("memory_ok")

# Register/unregister programmatically
monitor.register("db", lambda: True).unregister("db")
```

## Status Rules

- Checks return `bool`, `str`, `None`, or `CheckResult`
- Exceptions are caught and recorded as `FAIL`
- `overall` is the worst status across all results: `FAIL > WARN > UNKNOWN > OK`

## License

MIT
