import tempfile
import unittest
from pathlib import Path

from changeproof.core import JUnitCase, build_evidence, classify, parse_junit


class ClassificationTests(unittest.TestCase):
    def test_proven(self):
        self.assertEqual(classify("failed", "passed")[0], "PROVEN")

    def test_not_proven(self):
        self.assertEqual(classify("passed", "passed")[0], "NOT_PROVEN")

    def test_regression(self):
        self.assertEqual(classify("passed", "failed")[0], "REGRESSION")

    def test_broken(self):
        self.assertEqual(classify("failed", "failed")[0], "BROKEN")

    def test_skipped_is_inconclusive(self):
        self.assertEqual(classify("skipped", "passed")[0], "INCONCLUSIVE")

    def test_build_evidence_filters_changed_test_paths(self):
        before = {
            "tests.test_api::test_create": JUnitCase("tests.test_api::test_create", "failed")
        }
        after = {
            "tests.test_api::test_create": JUnitCase("tests.test_api::test_create", "passed")
        }
        rows = build_evidence(before, after, {"tests/test_api.py"})
        self.assertEqual([row.outcome for row in rows], ["PROVEN"])

    def test_junit_without_tests_package_prefix_matches_unique_stem(self):
        before = {"test_api::test_create": JUnitCase("test_api::test_create", "failed")}
        after = {"test_api::test_create": JUnitCase("test_api::test_create", "passed")}
        rows = build_evidence(before, after, {"tests/test_api.py"})
        self.assertEqual([row.outcome for row in rows], ["PROVEN"])

    def test_ambiguous_test_stems_are_not_guessed(self):
        cases = {"test_api::test_create": JUnitCase("test_api::test_create", "failed")}
        rows = build_evidence(
            cases, cases, {"tests/unit/test_api.py", "tests/integration/test_api.py"}
        )
        self.assertEqual(rows, [])

    def test_missing_test_is_inconclusive(self):
        before = {
            "tests.test_api::test_old": JUnitCase("tests.test_api::test_old", "failed")
        }
        self.assertEqual(
            build_evidence(before, {}, {"tests/test_api.py"})[0].outcome,
            "INCONCLUSIVE",
        )

    def test_parse_junit(self):
        xml = (
            '<testsuite><testcase classname="tests.test_api" name="test_ok" time="0.2"/>'
            '<testcase classname="tests.test_api" name="test_bad">'
            '<failure message="assertion failed"/></testcase>'
            '<testcase classname="tests.test_api" name="test_skip">'
            '<skipped message="platform"/></testcase></testsuite>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text(xml, encoding="utf-8")
            parsed = parse_junit(path)
        self.assertEqual(parsed["tests.test_api::test_ok"].outcome, "passed")
        self.assertEqual(parsed["tests.test_api::test_bad"].outcome, "failed")
        self.assertEqual(parsed["tests.test_api::test_skip"].outcome, "skipped")

    def test_duplicate_junit_test_identity_is_rejected(self):
        xml = (
            '<testsuite><testcase classname="tests.test_api" name="test_same"/>'
            '<testcase classname="tests.test_api" name="test_same"><failure/></testcase>'
            '</testsuite>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text(xml, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate test identity"):
                parse_junit(path)

    def test_parse_namespaced_junit(self):
        xml = (
            '<testsuites xmlns="urn:junit">'
            '<testsuite><testcase classname="test_api" name="test_ok"/>'
            '</testsuite></testsuites>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text(xml, encoding="utf-8")
            parsed = parse_junit(path)
        self.assertEqual(parsed["test_api::test_ok"].outcome, "passed")

    def test_oversized_junit_is_rejected_before_xml_parsing(self):
        from changeproof.core import MAX_JUNIT_BYTES

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "large.xml"
            with path.open("wb") as report:
                report.truncate(MAX_JUNIT_BYTES + 1)
            with self.assertRaisesRegex(ValueError, "safety limit"):
                parse_junit(path)

    def test_junit_rejects_dtd_and_entity_declarations(self):
        xml = (
            '<!DOCTYPE testsuite [<!ENTITY external SYSTEM "file:///etc/passwd">]>'
            '<testsuite><testcase name="test_read"><failure>&external;</failure>'
            '</testcase></testsuite>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text(xml, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must not contain DTD"):
                parse_junit(path)

    def test_malformed_junit_has_actionable_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text("<testsuite><testcase>", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "JUnit report is malformed"):
                parse_junit(path)

    def test_non_finite_or_negative_duration_is_normalized(self):
        xml = (
            '<testsuite><testcase name="nan" time="nan"/>'
            '<testcase name="negative" time="-1"/></testsuite>'
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report.xml"
            path.write_text(xml, encoding="utf-8")
            parsed = parse_junit(path)
        self.assertEqual(parsed["nan"].duration, 0.0)
        self.assertEqual(parsed["negative"].duration, 0.0)


if __name__ == "__main__":
    unittest.main()
