"""Tests for agent-health-monitor-py."""

from agent_health_monitor import HealthMonitor, CheckResult, HealthStatus


def test_register_and_run_bool_true():
    m = HealthMonitor()
    m.register("ok_check", lambda: True)
    report = m.run()
    assert report.overall == HealthStatus.OK
    assert len(report.results) == 1
    assert report.results[0].status == HealthStatus.OK


def test_register_and_run_bool_false():
    m = HealthMonitor()
    m.register("fail_check", lambda: False)
    report = m.run()
    assert report.overall == HealthStatus.FAIL


def test_check_decorator():
    m = HealthMonitor()

    @m.check("decorated")
    def chk():
        return True

    report = m.run()
    assert report.results[0].name == "decorated"
    assert report.results[0].status == HealthStatus.OK


def test_string_return():
    m = HealthMonitor()
    m.register("str_check", lambda: "all good")
    report = m.run()
    assert report.results[0].status == HealthStatus.OK
    assert report.results[0].message == "all good"


def test_none_return():
    m = HealthMonitor()
    m.register("none_check", lambda: None)
    report = m.run()
    assert report.results[0].status == HealthStatus.OK


def test_check_result_passthrough():
    m = HealthMonitor()

    def chk():
        return CheckResult("manual", HealthStatus.WARN, "watch out")

    m.register("manual", chk)
    report = m.run()
    assert report.results[0].status == HealthStatus.WARN
    assert report.results[0].message == "watch out"


def test_exception_becomes_fail():
    m = HealthMonitor()

    def bad():
        raise ConnectionError("unreachable")

    m.register("bad", bad)
    report = m.run()
    assert report.results[0].status == HealthStatus.FAIL
    assert "ConnectionError" in report.results[0].message


def test_aggregate_fail_wins():
    m = HealthMonitor()
    m.register("ok", lambda: True)
    m.register("fail", lambda: False)
    m.register("warn", lambda: CheckResult("warn", HealthStatus.WARN))
    report = m.run()
    assert report.overall == HealthStatus.FAIL


def test_aggregate_warn_beats_unknown():
    m = HealthMonitor()
    m.register("warn", lambda: CheckResult("warn", HealthStatus.WARN))
    m.register("unknown", lambda: CheckResult("unknown", HealthStatus.UNKNOWN))
    report = m.run()
    assert report.overall == HealthStatus.WARN


def test_aggregate_all_ok():
    m = HealthMonitor()
    m.register("a", lambda: True)
    m.register("b", lambda: "good")
    report = m.run()
    assert report.overall == HealthStatus.OK
    assert report.ok is True


def test_run_subset():
    m = HealthMonitor()
    m.register("a", lambda: True)
    m.register("b", lambda: False)
    report = m.run(names=["a"])
    assert len(report.results) == 1
    assert report.results[0].name == "a"


def test_run_unknown_name():
    m = HealthMonitor()
    report = m.run(names=["nonexistent"])
    assert report.results[0].status == HealthStatus.UNKNOWN
    assert "not registered" in report.results[0].message


def test_run_one():
    m = HealthMonitor()
    m.register("ping", lambda: True)
    result = m.run_one("ping")
    assert isinstance(result, CheckResult)
    assert result.status == HealthStatus.OK


def test_unregister():
    m = HealthMonitor()
    m.register("tmp", lambda: True)
    m.unregister("tmp")
    assert "tmp" not in m.check_names()


def test_check_names():
    m = HealthMonitor()
    m.register("x", lambda: True)
    m.register("y", lambda: True)
    names = m.check_names()
    assert set(names) == {"x", "y"}


def test_duration_recorded():
    m = HealthMonitor()
    m.register("timed", lambda: True)
    report = m.run()
    assert report.results[0].duration_ms >= 0.0


def test_by_status():
    m = HealthMonitor()
    m.register("ok1", lambda: True)
    m.register("ok2", lambda: "fine")
    m.register("fail1", lambda: False)
    report = m.run()
    ok_results = report.by_status(HealthStatus.OK)
    assert len(ok_results) == 2
    fail_results = report.by_status(HealthStatus.FAIL)
    assert len(fail_results) == 1


def test_summary():
    m = HealthMonitor()
    m.register("svc", lambda: True)
    report = m.run()
    s = report.summary()
    assert s["svc"] == "ok"


def test_report_ok_false_when_fail():
    m = HealthMonitor()
    m.register("bad", lambda: False)
    report = m.run()
    assert report.ok is False


def test_checked_at_set():
    import time

    before = time.time()
    m = HealthMonitor()
    m.register("t", lambda: True)
    report = m.run()
    assert report.checked_at >= before


def test_check_result_passthrough_gets_duration():
    m = HealthMonitor()

    def chk():
        return CheckResult("manual", HealthStatus.WARN, "watch out")

    m.register("manual", chk)
    result = m.run_one("manual")
    assert result.duration_ms >= 0.0


def test_non_string_non_bool_return_is_ok_with_str_message():
    m = HealthMonitor()
    m.register("count", lambda: 42)
    result = m.run_one("count")
    assert result.status == HealthStatus.OK
    assert result.message == "42"


def test_run_one_unknown_name_is_unknown():
    m = HealthMonitor()
    result = m.run_one("missing")
    assert result.status == HealthStatus.UNKNOWN
    assert "not registered" in result.message


def test_register_returns_self_for_chaining():
    m = HealthMonitor()
    returned = m.register("a", lambda: True).register("b", lambda: True)
    assert returned is m
    assert set(m.check_names()) == {"a", "b"}


def test_run_preserves_target_order():
    m = HealthMonitor()
    m.register("a", lambda: True)
    m.register("b", lambda: True)
    m.register("c", lambda: True)
    report = m.run(names=["c", "a", "b"])
    assert [r.name for r in report.results] == ["c", "a", "b"]


def test_empty_monitor_is_ok():
    m = HealthMonitor()
    report = m.run()
    assert report.results == []
    assert report.overall == HealthStatus.OK
    assert report.ok is True
