from changeproof.runner import classify, run_tests

def test_success_runs_in_snapshot(tmp_path):
    (tmp_path / "sentinel.txt").write_text("ok", encoding="utf-8")
    result = run_tests("python -c \"from pathlib import Path; assert Path('sentinel.txt').read_text() == 'ok'\"", tmp_path)
    assert result.passed and result.exit_code == 0
    assert len(result.output_sha256) == 64

def test_nonzero_exit_is_failure(tmp_path):
    result = run_tests("python -c \"raise SystemExit(7)\"", tmp_path)
    assert not result.passed and result.exit_code == 7

def test_timeout_is_explicit(tmp_path):
    result = run_tests("python -c \"import time; time.sleep(2)\"", tmp_path, timeout=1)
    assert result.timed_out and result.exit_code == 124

def test_verdict_matrix():
    from changeproof.runner import TestResult
    def make(code): return TestResult(["test"], code, 0.1, "", "", "0" * 64, False)
    assert classify(make(0), make(1)) == "regression"
    assert classify(make(1), make(0)) == "improvement"
    assert classify(make(0), make(0)) == "verified"
    assert classify(make(1), make(1)) == "inconclusive"
