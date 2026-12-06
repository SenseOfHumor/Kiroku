"""Render portable reports and enforce the security gate after artifact upload."""

import argparse
import html
import json
import os
from pathlib import Path


def cell(value):
    return (
        str(value)
        .replace("|", "\\|")
        .replace("\n", " ")
        .replace("\r", " ")
        .replace("`", "'")
    )


def build(folder: Path):
    errors = []

    def load(name):
        try:
            return json.loads((folder / name).read_text())
        except (OSError, ValueError) as exc:
            errors.append(f"{name}: {exc}")
            return {}

    sast = load("sast.json")
    sca = load("sca.json")
    oss = load("oss-inventory.json")
    for name in ("sast.sarif", "sca.sarif", "sbom.cdx.json"):
        if not load(name):
            errors.append(f"{name} is missing or empty.")
    errors.extend(f"Semgrep: {e.get('message', e)}" for e in sast.get("errors", []))
    errors.extend(
        f"OSS metadata: {p['name']} {p['version']}: {p['error']}"
        for p in oss.get("packages", [])
        if p.get("error")
    )
    for name in ("SAST_OUTCOME", "SCA_OUTCOME", "OSS_OUTCOME", "CONVERT_OUTCOME"):
        if os.environ.get(name, "success") != "success":
            errors.append(f"{name}: {os.environ.get(name)}")
    findings = sast.get("results", [])
    vulnerable = {
        (v["VulnerabilityID"], v["PkgName"], v["InstalledVersion"]): v
        for r in sca.get("Results", [])
        for v in r.get("Vulnerabilities", [])
    }
    blocking_sast = [
        f for f in findings if f.get("extra", {}).get("severity") == "ERROR"
    ]
    blocking_sca = [
        v for v in vulnerable.values() if v.get("Severity") in ("HIGH", "CRITICAL")
    ]
    inventory = oss.get("packages", [])
    if not inventory:
        errors.append("OSS package inventory is empty.")
    scanned_packages = {
        (p["Name"].lower().replace("_", "-"), p["Version"])
        for result in sca.get("Results", [])
        for p in result.get("Packages", [])
    }
    missing = [
        (p["name"], p["version"])
        for p in inventory
        if (p["name"].lower().replace("_", "-"), p["version"]) not in scanned_packages
    ]
    if missing:
        errors.append(f"SCA coverage missing {len(missing)} locked packages: {missing}")

    unknown = [p for p in inventory if p.get("license") == "UNKNOWN"]
    failed = bool(errors or blocking_sast or blocking_sca)
    lines = [
        "# Kiroku code scan",
        "",
        f"Gate: **{'FAIL' if failed else 'PASS'}**",
        "",
        "| Check | Findings | Blocking |",
        "|---|---:|---:|",
        f"| Semgrep SAST | {len(findings)} | {len(blocking_sast)} ERROR |",
        f"| Trivy dependency CVEs | {len(vulnerable)} | {len(blocking_sca)} HIGH/CRITICAL |",
        f"| OSS inventory / licenses | {len(inventory)} packages | {len(unknown)} unknown licenses (review) |",
        f"| Scanner / coverage errors | {len(errors)} | {len(errors)} |",
        "",
        "Reports cover locked dependencies, including development and platform-specific entries. License metadata is an inventory, not a legal compatibility determination. Model weights and separately installed FFmpeg are outside the Python lockfile.",
        "",
        "## Source findings",
        "",
        "| Severity | Rule | Location | Message |",
        "|---|---|---|---|",
    ]
    for f in findings[:100]:
        extra = f.get("extra", {})
        lines.append(
            "| "
            + " | ".join(
                map(
                    cell,
                    [
                        extra.get("severity"),
                        f.get("check_id"),
                        f"{f.get('path')}:{f.get('start', {}).get('line')}",
                        extra.get("message"),
                    ],
                )
            )
            + " |"
        )
    lines += [
        "",
        "## Dependency findings",
        "",
        "| Severity | Package | Installed | Advisory | Fixed version |",
        "|---|---|---|---|---|",
    ]
    for v in sorted(
        vulnerable.values(), key=lambda v: (v.get("Severity", ""), v["PkgName"])
    )[:100]:
        lines.append(
            "| "
            + " | ".join(
                map(
                    cell,
                    [
                        v.get("Severity"),
                        v["PkgName"],
                        v["InstalledVersion"],
                        v["VulnerabilityID"],
                        v.get("FixedVersion", "Not listed"),
                    ],
                )
            )
            + " |"
        )
    lines += ["", "## Scanner errors", ""] + (
        ["- " + cell(e) for e in errors] or ["None."]
    )
    lines += [
        "",
        "## Downloadable files",
        "",
        "`sast.json`, `sast.sarif`, `sca.json`, `sca.sarif`, `sbom.cdx.json`, `oss-inventory.json`, `oss-licenses.csv`, `summary.md`, `report.html`, and `gate.json`.",
        "",
        "The full JSON reports retain every finding; summary tables display at most 100 entries per scanner. Artifacts expire after 7 days.",
    ]
    markdown = "\n".join(lines) + "\n"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.md").write_text(markdown)
    (folder / "report.html").write_text(
        '<!doctype html><meta charset="utf-8"><title>Kiroku code scan</title><style>body{font:15px/1.6 system-ui;margin:32px;max-width:1100px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>Kiroku code scan</h1><pre>'
        + html.escape(markdown)
        + "</pre>"
    )
    (folder / "gate.json").write_text(
        json.dumps(
            {
                "failed": failed,
                "sast_blocking": len(blocking_sast),
                "sca_blocking": len(blocking_sca),
                "scanner_errors": errors,
            },
            indent=2,
        )
        + "\n"
    )
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as output:
            output.write(markdown)
    print(markdown)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--gate", action="store_true")
    args = parser.parse_args()
    if args.gate:
        try:
            gate = json.loads((args.reports / "gate.json").read_text())
            return int(bool(gate["failed"]))
        except (OSError, ValueError, KeyError):
            print("Security gate unavailable: report generation did not complete.")
            return 1
    build(args.reports)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
