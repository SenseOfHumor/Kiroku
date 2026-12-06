"""Render portable reports and enforce the security gate after artifact upload."""

import argparse
import base64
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
            value = json.loads((folder / name).read_text())
            if not isinstance(value, dict):
                raise ValueError("Expected a JSON object from the scanner.")
            return value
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
    # Every reported finding is actionable; do not allow warning/low-severity debt.
    blocking_sast = findings
    blocking_sca = list(vulnerable.values())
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
    failed = bool(errors or blocking_sast or blocking_sca or unknown)
    lines = [
        "# Kiroku code scan",
        "",
        f"Gate: **{'FAIL' if failed else 'PASS'}**",
        "",
        "| Check | Findings | Blocking |",
        "|---|---:|---:|",
        f"| Semgrep SAST | {len(findings)} | {len(blocking_sast)} all severities |",
        f"| Trivy dependency CVEs | {len(vulnerable)} | {len(blocking_sca)} all severities |",
        f"| OSS inventory / licenses | {len(inventory)} packages | {len(unknown)} unknown licenses (blocking) |",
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
        "## Comprehensive report",
        "",
        "Download the single `kiroku-code-scan.html` Actions artifact. It contains all source and dependency findings, the complete package/license inventory, SBOM, scanner errors, and embedded raw exports.",
        "",
        "The self-contained HTML includes every finding and downloadable raw scanner evidence. This Actions summary shows at most 100 findings per scanner; the comprehensive HTML is not truncated. Artifacts expire after 7 days.",
    ]
    markdown = "\n".join(lines) + "\n"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.md").write_text(markdown)
    (folder / "gate.json").write_text(
        json.dumps(
            {
                "failed": failed,
                "sast_blocking": len(blocking_sast),
                "sca_blocking": len(blocking_sca),
                "license_blocking": len(unknown),
                "scanner_errors": errors,
            },
            indent=2,
        )
        + "\n"
    )
    report = comprehensive_html(
        folder, findings, list(vulnerable.values()), inventory, errors, failed
    )
    (folder / "kiroku-code-scan.html").write_text(report, encoding="utf-8")
    # Local compatibility path; CI publishes only the comprehensive file above.
    (folder / "report.html").write_text(report, encoding="utf-8")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a") as output:
            output.write(markdown)
    print(markdown)


def comprehensive_html(folder, findings, vulnerabilities, inventory, errors, failed):
    def table(headers, rows):
        head = "".join(
            '<th scope="col">' + html.escape(str(h)) + "</th>" for h in headers
        )
        body = "".join(
            "<tr>"
            + "".join("<td>" + html.escape(str(c)) + "</td>" for c in row)
            + "</tr>"
            for row in rows
        )
        return (
            '<div class="table-wrap"><table><thead><tr>'
            + head
            + "</tr></thead><tbody>"
            + body
            + "</tbody></table></div>"
            if body
            else "<p>No findings.</p>"
        )

    try:
        sbom = json.loads((folder / "sbom.cdx.json").read_text())
    except (OSError, ValueError):
        sbom = {}
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'"><title>Kiroku comprehensive CodeScan</title><style>body{font:15px/1.6 system-ui;color:#292a2e;background:white;max-width:1200px;margin:40px auto;padding:0 24px}h1{font-size:32px}h2{margin-top:36px}a{color:#1868db}.table-wrap{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:10px;border-bottom:1px solid #e4e2e7;text-align:left;overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere}nav{display:flex;gap:16px;flex-wrap:wrap}.status{padding:16px;background:#e9f2fe;border-radius:14px}details{margin:12px 0}summary{cursor:pointer}</style><h1>Kiroku comprehensive CodeScan</h1>'
    ]
    parts += [
        '<p class="status">Gate: <strong>'
        + ("FAIL" if failed else "PASS")
        + "</strong> · "
        + str(len(findings))
        + " SAST findings · "
        + str(len(vulnerabilities))
        + " dependency CVEs · "
        + str(len(inventory))
        + " inventoried packages · "
        + str(sum(p.get("license") == "UNKNOWN" for p in inventory))
        + " unknown licenses · "
        + str(len(errors))
        + " scanner/coverage errors</p>",
        "<p>All finding severities and unknown licenses block the gate. Python lockfile coverage includes development and platform dependencies. Model weights and separately installed FFmpeg are outside this scan. License metadata is an inventory, not a legal compatibility determination.</p>",
        '<nav><a href="#sast">SAST</a><a href="#sca">Dependencies</a><a href="#oss">OSS & licenses</a><a href="#sbom">SBOM</a><a href="#errors">Scanner health</a><a href="#evidence">Raw evidence</a></nav>',
    ]
    parts += [
        '<h2 id="sast">Source analysis · Semgrep CE</h2>',
        table(
            ["Severity", "Rule", "Location", "Finding"],
            [
                [
                    f.get("extra", {}).get("severity", ""),
                    f.get("check_id", ""),
                    str(f.get("path", ""))
                    + ":"
                    + str(f.get("start", {}).get("line", "")),
                    f.get("extra", {}).get("message", ""),
                ]
                for f in findings
            ],
        ),
    ]
    parts += [
        '<h2 id="sca">Dependency vulnerabilities · Trivy</h2>',
        table(
            ["Severity", "Package", "Installed", "Advisory", "Fixed in", "Description"],
            [
                [
                    v.get("Severity", ""),
                    v.get("PkgName", ""),
                    v.get("InstalledVersion", ""),
                    v.get("VulnerabilityID", ""),
                    v.get("FixedVersion", "Not listed"),
                    v.get("Title") or v.get("Description", ""),
                ]
                for v in vulnerabilities
            ],
        ),
    ]
    parts += [
        '<h2 id="oss">Complete OSS & license inventory</h2>',
        table(
            ["Package", "Version", "Declared license", "Metadata status"],
            [
                [
                    p["name"],
                    p["version"],
                    p.get("license", "UNKNOWN"),
                    p.get("error") or "Retrieved",
                ]
                for p in inventory
            ],
        ),
    ]
    components = sbom.get("components", []) if isinstance(sbom, dict) else []
    parts += [
        '<h2 id="sbom">Software bill of materials · CycloneDX</h2>',
        table(
            ["Component", "Version", "Type", "Package URL"],
            [
                [
                    c.get("name", ""),
                    c.get("version", ""),
                    c.get("type", ""),
                    c.get("purl", ""),
                ]
                for c in components
            ],
        ),
    ]
    parts += [
        '<h2 id="errors">Scanner health & coverage</h2>',
        "<pre>"
        + html.escape(
            "\n".join(errors)
            if errors
            else "All required scanners and coverage checks completed successfully."
        )
        + "</pre>",
        '<h2 id="evidence">Embedded raw evidence</h2><p>These downloads are embedded inside this report and require no network connection.</p>',
    ]
    for name in (
        "sast.json",
        "sast.sarif",
        "sca.json",
        "sca.sarif",
        "oss-inventory.json",
        "oss-licenses.csv",
        "sbom.cdx.json",
        "gate.json",
    ):
        path = folder / name
        if path.exists():
            mime = "text/csv" if name.endswith(".csv") else "application/json"
            encoded = base64.b64encode(path.read_bytes()).decode()
            parts.append(
                f'<p><a download="{name}" href="data:{mime};base64,{encoded}">{name}</a></p>'
            )
    parts.append("</html>")
    return "".join(parts)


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
