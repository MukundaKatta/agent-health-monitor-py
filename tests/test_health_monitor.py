"""Tests for agent-health-monitor-py.

Runnable with the standard library only::

    python3 -m unittest discover -s tests
"""

import os
import sys
import time
import unittest

# Make the package importable from ``src/`` without an editable install,
# so the suite runs both locally and in CI with a plain checkout.
_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from agent_health_monitor import (  # noqa: E402
    CheckResult,
    HealthMonitor,
    HealthReport,
    HealthStatus,
)


class RegistrationTests(unittest.TestCase):
    def test_register_returns_self_for_chaining(self):
        m = HealthMonitor()
        returned = m.register("a", lambda: True).register("b", lambda: True)
        self.assertIs(returned, m)
        self.assertEqual(set(m.check_names()), {"a", "b"})

    def test_check_decorator_registers_and_returns_function(self):
        m = HealthMonitor()

        @m.check("decorated")
        def chk():
            return True

        # The decorated function is returned unchanged and still callable.
        self.assertIs(m._checks["decorated"], chk)
        self.assertTrue(chk())
        report = m.run()
        self.assertEqual(report.results[0].name, "decorated")
        self.assertEqual(report.results[0].status, HealthStatus.OK)

    def test_check_names_preserves_registration_order(self):
        m = HealthMonitor()
        m.register("x", lambda: True)
        m.register("y", lambda: True)
        m.register("z", lambda: True)
        self.assertEqual(m.check_names(), ["x", "y", "z"])

    def test_re_registering_same_name_replaces_check(self):
        m = HealthMonitor()
        m.register("svc", lambda: True)
        m.register("svc", lambda: False)
        self.assertEqual(m.check_names(), ["svc"])
        self.assertEqual(m.run_one("svc").status, HealthStatus.FAIL)

    def test_unregister(self):
        m = HealthMonitor()
        m.register("tmp", lambda: True)
        m.unregister("tmp")
        self.assertNotIn("tmp", m.check_names())

    def test_unregister_missing_is_noop(self):
        m = HealthMonitor()
        # Should not raise even though nothing is registered.
        returned = m.unregister("never")
        self.assertIs(returned, m)


class CoercionTests(unittest.TestCase):
    def test_bool_true_is_ok(self):
        m = HealthMonitor()
        m.register("ok_check", lambda: True)
        result = m.run_one("ok_check")
        self.assertEqual(result.status, HealthStatus.OK)

    def test_bool_false_is_fail(self):
        m = HealthMonitor()
        m.register("fail_check", lambda: False)
        self.assertEqual(m.run_one("fail_check").status, HealthStatus.FAIL)

    def test_string_return_is_ok_with_message(self):
        m = HealthMonitor()
        m.register("str_check", lambda: "all good")
        result = m.run_one("str_check")
        self.assertEqual(result.status, HealthStatus.OK)
        self.assertEqual(result.message, "all good")

    def test_none_return_is_ok(self):
        m = HealthMonitor()
        m.register("none_check", lambda: None)
        self.assertEqual(m.run_one("none_check").status, HealthStatus.OK)

    def test_check_result_passthrough(self):
        m = HealthMonitor()
        m.register(
            "manual", lambda: CheckResult("manual", HealthStatus.WARN, "watch out")
        )
        result = m.run_one("manual")
        self.assertEqual(result.status, HealthStatus.WARN)
        self.assertEqual(result.message, "watch out")

    def test_check_result_passthrough_preserves_metadata(self):
        m = HealthMonitor()
        meta = {"region": "us-east-1"}
        m.register(
            "meta",
            lambda: CheckResult("meta", HealthStatus.OK, metadata=meta),
        )
        result = m.run_one("meta")
        self.assertEqual(result.metadata, {"region": "us-east-1"})

    def test_non_string_non_bool_return_is_ok_with_str_message(self):
        m = HealthMonitor()
        m.register("count", lambda: 42)
        result = m.run_one("count")
        self.assertEqual(result.status, HealthStatus.OK)
        self.assertEqual(result.message, "42")

    def test_bool_is_not_treated_as_int(self):
        # bool is a subclass of int; ensure True/False take the bool branch,
        # not the "non-string non-bool" branch.
        m = HealthMonitor()
        m.register("t", lambda: True)
        m.register("f", lambda: False)
        self.assertEqual(m.run_one("t").message, "")
        self.assertEqual(m.run_one("f").message, "")


class ExceptionTests(unittest.TestCase):
    def test_exception_becomes_fail_with_repr_message(self):
        m = HealthMonitor()

        def bad():
            raise ConnectionError("unreachable")

        m.register("bad", bad)
        result = m.run_one("bad")
        self.assertEqual(result.status, HealthStatus.FAIL)
        self.assertIn("ConnectionError", result.message)
        self.assertIn("unreachable", result.message)

    def test_exception_still_records_duration(self):
        m = HealthMonitor()

        def bad():
            raise RuntimeError("boom")

        m.register("bad", bad)
        result = m.run_one("bad")
        self.assertGreaterEqual(result.duration_ms, 0.0)

    def test_one_failing_check_does_not_abort_others(self):
        m = HealthMonitor()
        m.register("good", lambda: True)
        m.register("bad", lambda: (_ for _ in ()).throw(ValueError("x")))
        m.register("also_good", lambda: True)
        report = m.run()
        statuses = {r.name: r.status for r in report.results}
        self.assertEqual(statuses["good"], HealthStatus.OK)
        self.assertEqual(statuses["bad"], HealthStatus.FAIL)
        self.assertEqual(statuses["also_good"], HealthStatus.OK)


class AggregationTests(unittest.TestCase):
    def test_fail_wins(self):
        m = HealthMonitor()
        m.register("ok", lambda: True)
        m.register("fail", lambda: False)
        m.register("warn", lambda: CheckResult("warn", HealthStatus.WARN))
        self.assertEqual(m.run().overall, HealthStatus.FAIL)

    def test_warn_beats_unknown(self):
        m = HealthMonitor()
        m.register("warn", lambda: CheckResult("warn", HealthStatus.WARN))
        m.register("unknown", lambda: CheckResult("unknown", HealthStatus.UNKNOWN))
        self.assertEqual(m.run().overall, HealthStatus.WARN)

    def test_unknown_beats_ok(self):
        m = HealthMonitor()
        m.register("ok", lambda: True)
        report = m.run(names=["ok", "missing"])
        self.assertEqual(report.overall, HealthStatus.UNKNOWN)

    def test_all_ok(self):
        m = HealthMonitor()
        m.register("a", lambda: True)
        m.register("b", lambda: "good")
        report = m.run()
        self.assertEqual(report.overall, HealthStatus.OK)
        self.assertTrue(report.ok)

    def test_empty_monitor_is_ok(self):
        m = HealthMonitor()
        report = m.run()
        self.assertEqual(report.results, [])
        self.assertEqual(report.overall, HealthStatus.OK)
        self.assertTrue(report.ok)


class RunTests(unittest.TestCase):
    def test_run_subset(self):
        m = HealthMonitor()
        m.register("a", lambda: True)
        m.register("b", lambda: False)
        report = m.run(names=["a"])
        self.assertEqual(len(report.results), 1)
        self.assertEqual(report.results[0].name, "a")

    def test_run_preserves_target_order(self):
        m = HealthMonitor()
        m.register("a", lambda: True)
        m.register("b", lambda: True)
        m.register("c", lambda: True)
        report = m.run(names=["c", "a", "b"])
        self.assertEqual([r.name for r in report.results], ["c", "a", "b"])

    def test_run_empty_names_list_runs_nothing(self):
        m = HealthMonitor()
        m.register("a", lambda: True)
        report = m.run(names=[])
        self.assertEqual(report.results, [])
        self.assertEqual(report.overall, HealthStatus.OK)

    def test_run_unknown_name(self):
        m = HealthMonitor()
        report = m.run(names=["nonexistent"])
        self.assertEqual(report.results[0].status, HealthStatus.UNKNOWN)
        self.assertIn("not registered", report.results[0].message)

    def test_run_one(self):
        m = HealthMonitor()
        m.register("ping", lambda: True)
        result = m.run_one("ping")
        self.assertIsInstance(result, CheckResult)
        self.assertEqual(result.status, HealthStatus.OK)

    def test_run_one_unknown_name_is_unknown(self):
        m = HealthMonitor()
        result = m.run_one("missing")
        self.assertEqual(result.status, HealthStatus.UNKNOWN)
        self.assertIn("not registered", result.message)

    def test_duration_recorded(self):
        m = HealthMonitor()
        m.register("timed", lambda: True)
        self.assertGreaterEqual(m.run_one("timed").duration_ms, 0.0)

    def test_check_result_passthrough_gets_duration(self):
        m = HealthMonitor()
        m.register("manual", lambda: CheckResult("manual", HealthStatus.WARN, "x"))
        self.assertGreaterEqual(m.run_one("manual").duration_ms, 0.0)

    def test_checked_at_is_set(self):
        before = time.time()
        m = HealthMonitor()
        m.register("t", lambda: True)
        report = m.run()
        self.assertGreaterEqual(report.checked_at, before)


class HealthReportTests(unittest.TestCase):
    def test_report_ok_property(self):
        m = HealthMonitor()
        m.register("bad", lambda: False)
        report = m.run()
        self.assertFalse(report.ok)

    def test_by_status(self):
        m = HealthMonitor()
        m.register("ok1", lambda: True)
        m.register("ok2", lambda: "fine")
        m.register("fail1", lambda: False)
        report = m.run()
        self.assertEqual(len(report.by_status(HealthStatus.OK)), 2)
        self.assertEqual(len(report.by_status(HealthStatus.FAIL)), 1)
        self.assertEqual(report.by_status(HealthStatus.WARN), [])

    def test_summary(self):
        m = HealthMonitor()
        m.register("svc", lambda: True)
        m.register("down", lambda: False)
        summary = m.run().summary()
        self.assertEqual(summary, {"svc": "ok", "down": "fail"})

    def test_report_is_dataclass_with_expected_fields(self):
        report = HealthReport(results=[], overall=HealthStatus.OK)
        self.assertEqual(report.results, [])
        self.assertEqual(report.overall, HealthStatus.OK)
        self.assertIsInstance(report.checked_at, float)


if __name__ == "__main__":
    unittest.main()
