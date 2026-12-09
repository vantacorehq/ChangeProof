from changeproof.report import build_report, render_markdown, write_json, write_markdown

def sample_report():
    diff = {"base": "a" * 40, "head": "b" * 40, "files_changed": 1, "additions": 2,
            "deletions": 1, "files": [{"path": "module.py", "additions": 2, "deletions": 1}], "patch_sha256": "c" * 64}
    tests = {"exit_code": 0, "passed": True, "duration_seconds": 0.1, "output_sha256": "d" * 64}
    return build_report("/repo", diff, {"revision": "a"}, {"revision": "b"}, tests, tests, "verified")

def test_report_files_and_markdown(tmp_path):
    report = sample_report()
    json_path, md_path = tmp_path / "nested/report.json", tmp_path / "nested/report.md"
    write_json(report, json_path)
    write_markdown(report, md_path)
    assert '"verdict": "verified"' in json_path.read_text(encoding="utf-8")
    assert "VERIFIED" in md_path.read_text(encoding="utf-8")
    assert render_markdown(report).endswith("\n")
