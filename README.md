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

## How check return values map to status

A check is any zero-argument callable. Its return value is coerced as follows:

| Return value             | Resulting status                          |
| ------------------------ | ----------------------------------------- |
| `True`                   | `OK`                                      |
| `False`                  | `FAIL`                                     |
| `str`                    | `OK`, with the string as the message      |
| `None`                   | `OK`                                       |
| any other value          | `OK`, with `str(value)` as the message    |
| a `CheckResult`          | used as-is (status, message, metadata kept) |
| raises an exception      | `FAIL`, with `repr(exc)` as the message   |

Notes:

- A check requested via `run(names=[...])` (or `run_one`) that was never
  registered yields an `UNKNOWN` result with the message `"Check not registered"`.
- `overall` is the worst status across all results, ordered
  `FAIL > WARN > UNKNOWN > OK`. An empty monitor reports `OK`.
- `duration_ms` is filled in automatically by the monitor, even when the check
  returns its own `CheckResult` or raises.

## API

### `HealthMonitor`

- `check(name)` — decorator that registers the decorated function under `name`.
- `register(name, fn) -> HealthMonitor` — register a check; returns `self` for chaining.
- `unregister(name) -> HealthMonitor` — remove a check (no-op if absent); returns `self`.
- `run(names=None) -> HealthReport` — run all checks, or just `names`, preserving the
  requested order.
- `run_one(name) -> CheckResult` — run a single check and return its result.
- `check_names() -> list[str]` — names of registered checks, in registration order.

### `HealthReport`

- `results: list[CheckResult]` — one result per check, in run order.
- `overall: HealthStatus` — aggregated worst status.
- `checked_at: float` — Unix timestamp of when the report was produced.
- `ok: bool` — `True` only when `overall` is `OK`.
- `by_status(status) -> list[CheckResult]` — results matching `status`.
- `summary() -> dict[str, str]` — `{check_name: status_value}` mapping.

### `CheckResult`

Dataclass with `name`, `status` (`HealthStatus`), `message`, `duration_ms`, and
`metadata` (a free-form dict).

### `HealthStatus`

Enum: `OK`, `WARN`, `FAIL`, `UNKNOWN`.

## Development

Run the test suite with the standard library only (no third-party deps required):

```bash
python -m unittest discover -s tests
```

## License

MIT
