import json
from pathlib import Path

from security.report import build


def sample_reports(folder: Path):
    data = {
        "sast.json": {"results": [], "errors": []},
        "sca.json": {
            "Results": [
                {
                    "Target": "uv.lock",
                    "Packages": [{"Name": "demo", "Version": "1.0"}],
                    "Vulnerabilities": [],
                }
            ]
        },
        "oss-inventory.json": {
            "packages": [
                {"name": "demo", "version": "1.0", "license": "MIT", "error": None}
            ]
        },
        "sast.sarif": {"version": "2.1.0", "runs": []},
        "sca.sarif": {"version": "2.1.0", "runs": []},
        "sbom.cdx.json": {
            "bomFormat": "CycloneDX",
            "components": [{"name": "demo", "version": "1.0"}],
        },
    }
    for name, value in data.items():
        (folder / name).write_text(json.dumps(value))
    return data


def gate(folder):
    build(folder)
    return json.loads((folder / "gate.json").read_text())


def test_security_gate_blocks_unknown_licenses(tmp_path):
    data = sample_reports(tmp_path)
    data["oss-inventory.json"]["packages"][0]["license"] = "UNKNOWN"
    (tmp_path / "oss-inventory.json").write_text(json.dumps(data["oss-inventory.json"]))
    assert gate(tmp_path)["failed"] is True
    assert "unknown licenses" in (tmp_path / "summary.md").read_text()


def test_security_gate_blocks_high_vulns_and_preserves_html_safety(tmp_path):
    data = sample_reports(tmp_path)
    data["sca.json"]["Results"][0]["Vulnerabilities"] = [
        {
            "VulnerabilityID": "CVE-EXAMPLE",
            "PkgName": "<script>demo</script>",
            "InstalledVersion": "1.0",
            "Severity": "HIGH",
        }
    ]
    (tmp_path / "sca.json").write_text(json.dumps(data["sca.json"]))
    result = gate(tmp_path)
    assert result["failed"] and result["sca_blocking"] == 1
    assert "<script>demo</script>" not in (tmp_path / "report.html").read_text()
    assert "&lt;script&gt;" in (tmp_path / "report.html").read_text()


def test_missing_or_incomplete_scans_cannot_pass(tmp_path, monkeypatch):
    sample_reports(tmp_path)
    (tmp_path / "sast.json").unlink()
    monkeypatch.setenv("SAST_OUTCOME", "failure")
    assert gate(tmp_path)["failed"]
    assert (tmp_path / "summary.md").is_file()
    assert (tmp_path / "report.html").is_file()


def test_sca_must_cover_every_locked_inventory_entry(tmp_path):
    data = sample_reports(tmp_path)
    data["sca.json"]["Results"][0]["Packages"] = []
    (tmp_path / "sca.json").write_text(json.dumps(data["sca.json"]))
    result = gate(tmp_path)
    assert result["failed"]
    assert any("coverage missing" in e for e in result["scanner_errors"])


def test_source_error_is_blocking_even_without_dependency_cves(tmp_path):
    data = sample_reports(tmp_path)
    data["sast.json"]["results"] = [
        {
            "check_id": "test-source-rule",
            "path": "kiroku/example.py",
            "start": {"line": 1},
            "extra": {"severity": "ERROR", "message": "Example injection finding"},
        }
    ]
    (tmp_path / "sast.json").write_text(json.dumps(data["sast.json"]))
    result = gate(tmp_path)
    assert result["failed"] and result["sast_blocking"] == 1


def test_comprehensive_report_contains_all_findings_and_embedded_evidence(tmp_path):
    import base64
    import re

    data = sample_reports(tmp_path)
    data["sast.json"]["results"] = [
        {
            "check_id": f"rule-{i}",
            "path": "demo.py",
            "start": {"line": i + 1},
            "extra": {"severity": "WARNING", "message": f"Finding number {i}"},
        }
        for i in range(125)
    ]
    (tmp_path / "sast.json").write_text(json.dumps(data["sast.json"]))
    result = gate(tmp_path)
    assert result["failed"] and result["sast_blocking"] == 125
    report = (tmp_path / "kiroku-code-scan.html").read_text()
    assert "Finding number 124" in report
    assert "Declared license" in report and "CycloneDX" in report
    encoded = re.search(
        r'download="sast.json" href="data:application/json;base64,([^"]+)"', report
    )[1]
    assert json.loads(base64.b64decode(encoded)) == data["sast.json"]


def test_low_severity_vulnerability_is_also_blocking(tmp_path):
    data = sample_reports(tmp_path)
    data["sca.json"]["Results"][0]["Vulnerabilities"] = [
        {
            "VulnerabilityID": "CVE-LOW",
            "PkgName": "demo",
            "InstalledVersion": "1.0",
            "Severity": "LOW",
        }
    ]
    (tmp_path / "sca.json").write_text(json.dumps(data["sca.json"]))
    assert gate(tmp_path)["sca_blocking"] == 1


def test_malformed_scanner_document_still_produces_comprehensive_report(tmp_path):
    sample_reports(tmp_path)
    (tmp_path / "sast.json").write_text("[]")
    result = gate(tmp_path)
    assert result["failed"]
    assert any("Expected a JSON object" in error for error in result["scanner_errors"])
    assert (tmp_path / "kiroku-code-scan.html").is_file()


def test_clean_report_separates_inventory_from_issues_and_collapses_evidence(tmp_path):
    from html.parser import HTMLParser

    class VisibleReport(HTMLParser):
        def __init__(self):
            super().__init__()
            self.depth = 0
            self.text = []

        def handle_starttag(self, tag, attrs):
            if tag == "details":
                assert "open" not in dict(attrs)
                self.depth += 1

        def handle_endtag(self, tag):
            if tag == "details":
                self.depth -= 1

        def handle_data(self, text):
            if self.depth == 0:
                self.text.append(text)

    sample_reports(tmp_path)
    assert not gate(tmp_path)["failed"]
    parser = VisibleReport()
    parser.feed((tmp_path / "kiroku-code-scan.html").read_text())
    visible = " ".join(parser.text)
    assert "No security findings. All scans completed." in visible
    assert "1 dependency checked." in visible
    assert "demo" not in visible
    assert "Action required" not in visible
    assert len((tmp_path / "summary.md").read_text().splitlines()) < 25


def test_failed_report_keeps_actionable_findings_outside_collapsed_evidence(tmp_path):
    data = sample_reports(tmp_path)
    data["sast.json"]["results"] = [
        {
            "path": "app.py",
            "start": {"line": 7},
            "extra": {"severity": "WARNING", "message": "Real source issue"},
            "check_id": "example",
        }
    ]
    (tmp_path / "sast.json").write_text(json.dumps(data["sast.json"]))
    assert gate(tmp_path)["failed"]
    report = (tmp_path / "kiroku-code-scan.html").read_text()
    assert report.index("Real source issue") < report.index(
        '<details class="evidence">'
    )
    assert "Action required" in report


def test_fixture_builds_and_default_cli_cannot_publish_actions_summary(
    tmp_path, monkeypatch
):
    import sys

    from security.report import main

    reports = tmp_path / "inputs"
    reports.mkdir()
    data = sample_reports(reports)
    data["oss-inventory.json"]["packages"][0]["license"] = "UNKNOWN"
    (reports / "oss-inventory.json").write_text(json.dumps(data["oss-inventory.json"]))
    summary = tmp_path / "github-step-summary.md"
    summary.write_text("Existing job summary\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    markdown = build(reports)
    assert "CodeScan — FAIL" in markdown
    assert summary.read_text() == "Existing job summary\n"
    monkeypatch.setattr(sys, "argv", ["report.py", "--reports", str(reports)])
    assert main() == 0
    assert summary.read_text() == "Existing job summary\n"


def test_only_explicit_cli_publication_writes_one_real_summary(tmp_path, monkeypatch):
    import sys

    from security.report import main

    reports = tmp_path / "inputs"
    reports.mkdir()
    sample_reports(reports)
    summary = tmp_path / "github-step-summary.md"
    summary.write_text("Old output\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(
        sys, "argv", ["report.py", "--reports", str(reports), "--publish-summary"]
    )
    assert main() == 0
    assert main() == 0
    published = summary.read_text()
    assert published.count("# CodeScan — PASS") == 1
    assert "FAIL" not in published
    monkeypatch.setattr(sys, "argv", ["report.py", "--reports", str(reports), "--gate"])
    assert main() == 0
    assert summary.read_text() == published
