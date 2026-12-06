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


def test_security_gate_passes_complete_scans_with_review_only_license(tmp_path):
    data = sample_reports(tmp_path)
    data["oss-inventory.json"]["packages"][0]["license"] = "UNKNOWN"
    (tmp_path / "oss-inventory.json").write_text(json.dumps(data["oss-inventory.json"]))
    assert gate(tmp_path)["failed"] is False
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
