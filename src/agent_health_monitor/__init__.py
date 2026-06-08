"""agent-health-monitor-py — register and run named health checks for agent systems."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class HealthStatus(Enum):
    """Severity of a single check or of an aggregated report.

    Ordered worst-to-best for aggregation purposes:
    ``FAIL > WARN > UNKNOWN > OK``.
    """

    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    UNKNOWN = "unknown"


@dataclass
class CheckResult:
    """The outcome of running a single named health check.

    Attributes:
        name: Identifier of the check that produced this result.
        status: The resulting :class:`HealthStatus`.
        message: Optional human-readable detail.
        duration_ms: Wall-clock time the check took, in milliseconds.
            Populated automatically by :meth:`HealthMonitor.run`.
        metadata: Arbitrary extra data attached by the check.
    """

    name: str
    status: HealthStatus
    message: str = ""
    duration_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class HealthReport:
    """The aggregated outcome of running one or more checks.

    Attributes:
        results: One :class:`CheckResult` per check that was run, in run order.
        overall: The worst status across ``results`` (see :class:`HealthStatus`).
        checked_at: Unix timestamp of when the report was produced.
    """

    results: list[CheckResult]
    overall: HealthStatus
    checked_at: float = field(default_factory=time.time)

    @property
    def ok(self) -> bool:
        """``True`` only when the overall status is :attr:`HealthStatus.OK`."""
        return self.overall == HealthStatus.OK

    def by_status(self, status: HealthStatus) -> list[CheckResult]:
        """Return the results whose status equals ``status``."""
        return [r for r in self.results if r.status == status]

    def summary(self) -> dict[str, str]:
        """Return a ``{check_name: status_value}`` mapping for the report."""
        return {r.name: r.status.value for r in self.results}


class HealthMonitor:
    """
    Register and run named health checks for agent systems.

    Checks are plain callables that return a bool, a string, or a CheckResult.
    Run all checks with .run() and get a HealthReport.

    Example::

        monitor = HealthMonitor()

        @monitor.check("api_reachable")
        def check_api():
            resp = requests.get("https://api.example.com/health", timeout=2)
            return resp.ok

        @monitor.check("memory_ok")
        def check_memory():
            import psutil
            pct = psutil.virtual_memory().percent / 100
            if pct > 0.9:
                return CheckResult("memory_ok", HealthStatus.FAIL, f"Memory {pct:.0%}")
            if pct > 0.8:
                return CheckResult("memory_ok", HealthStatus.WARN, f"Memory {pct:.0%}")
            return True

        report = monitor.run()
        print(report.overall)
    """

    def __init__(self) -> None:
        self._checks: dict[str, Callable[[], Any]] = {}

    def check(self, name: str) -> Callable[[Callable[[], Any]], Callable[[], Any]]:
        """Return a decorator that registers a health check under ``name``.

        The decorated function is returned unchanged, so it can still be
        called directly. Registering a second check with the same ``name``
        replaces the first.
        """

        def decorator(fn: Callable[[], Any]) -> Callable[[], Any]:
            self._checks[name] = fn
            return fn

        return decorator

    def register(self, name: str, fn: Callable[[], Any]) -> "HealthMonitor":
        """Register a check function by name."""
        self._checks[name] = fn
        return self

    def unregister(self, name: str) -> "HealthMonitor":
        """Remove a registered check. No-op if ``name`` is not registered."""
        self._checks.pop(name, None)
        return self

    def run(self, names: list[str] | None = None) -> HealthReport:
        """
        Run all (or selected) checks and return a HealthReport.
        Checks that raise are recorded as FAIL.
        """
        targets = names if names is not None else list(self._checks.keys())
        results: list[CheckResult] = []

        for name in targets:
            fn = self._checks.get(name)
            if fn is None:
                results.append(
                    CheckResult(
                        name=name,
                        status=HealthStatus.UNKNOWN,
                        message="Check not registered",
                    )
                )
                continue
            start = time.monotonic()
            try:
                raw = fn()
                elapsed = (time.monotonic() - start) * 1000
                result = self._coerce(name, raw, elapsed)
            except Exception as exc:
                elapsed = (time.monotonic() - start) * 1000
                result = CheckResult(
                    name=name,
                    status=HealthStatus.FAIL,
                    message=repr(exc),
                    duration_ms=elapsed,
                )
            results.append(result)

        overall = self._aggregate(results)
        return HealthReport(results=results, overall=overall)

    def run_one(self, name: str) -> CheckResult:
        """Run a single named check."""
        report = self.run([name])
        return report.results[0]

    def check_names(self) -> list[str]:
        """Return the names of all registered checks, in registration order."""
        return list(self._checks.keys())

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _coerce(name: str, raw: Any, elapsed_ms: float) -> CheckResult:
        if isinstance(raw, CheckResult):
            raw.duration_ms = elapsed_ms
            return raw
        if isinstance(raw, bool):
            status = HealthStatus.OK if raw else HealthStatus.FAIL
            return CheckResult(name=name, status=status, duration_ms=elapsed_ms)
        if isinstance(raw, str):
            return CheckResult(
                name=name, status=HealthStatus.OK, message=raw, duration_ms=elapsed_ms
            )
        if raw is None:
            return CheckResult(
                name=name, status=HealthStatus.OK, duration_ms=elapsed_ms
            )
        return CheckResult(
            name=name, status=HealthStatus.OK, message=str(raw), duration_ms=elapsed_ms
        )

    @staticmethod
    def _aggregate(results: list[CheckResult]) -> HealthStatus:
        statuses = {r.status for r in results}
        if HealthStatus.FAIL in statuses:
            return HealthStatus.FAIL
        if HealthStatus.WARN in statuses:
            return HealthStatus.WARN
        if HealthStatus.UNKNOWN in statuses:
            return HealthStatus.UNKNOWN
        return HealthStatus.OK


__all__ = ["HealthMonitor", "HealthReport", "CheckResult", "HealthStatus"]
