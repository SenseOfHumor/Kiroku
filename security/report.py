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
    issue_count = len(findings) + len(vulnerable) + len(unknown)
    lines = [
        f"# CodeScan — {'FAIL' if failed else 'PASS'}",
        "",
        "**No security findings. All scans completed.**"
        if not failed
        else f"**{issue_count} security/license findings · {len(errors)} scan errors.**",
        "",
        "| Check | Issues |",
        "|---|---:|",
        f"| Source analysis (SAST) | {len(findings)} |",
        f"| Dependency vulnerabilities (SCA) | {len(vulnerable)} |",
        f"| OSS / unknown licenses | {len(unknown)} |",
        f"| Scanner / coverage errors | {len(errors)} |",
        "",
        f"Coverage: **{len(inventory)} {'dependency' if len(inventory) == 1 else 'dependencies'} checked**.",
        "",
    ]
    if failed:
        lines += ["<details open><summary>Action required</summary>", ""]
        for finding in findings[:100]:
            extra = finding.get("extra", {})
            lines.append(
                f"- SAST {cell(extra.get('severity', ''))}: {cell(finding.get('path', ''))}:{finding.get('start', {}).get('line', '')} — {cell(extra.get('message', ''))[:300]}"
            )
        for vuln in list(vulnerable.values())[:100]:
            lines.append(
                f"- SCA {cell(vuln.get('Severity', ''))}: {cell(vuln['PkgName'])} {cell(vuln['InstalledVersion'])} — {cell(vuln['VulnerabilityID'])}; fixed in {cell(vuln.get('FixedVersion', 'not listed'))}."
            )
        lines += [
            f"- Unknown license: {cell(package['name'])} {cell(package['version'])}"
            for package in unknown[:100]
        ]
        lines += ["- Scan error: " + cell(error) for error in errors[:100]]
        lines += ["", "</details>", ""]
    lines += [
        "Download **kiroku-code-scan.html** from this run’s single CodeScan artifact. Full inventory, SBOM and raw evidence are collapsed inside it.",
        "",
        "<details><summary>Scope & policy</summary>",
        "",
        "All finding severities and unknown licenses block the gate. Coverage includes locked development/platform dependencies; model weights and system FFmpeg are outside this scan. The HTML retains all evidence; this summary caps each issue category at 100 entries. Artifacts expire after seven days.",
        "",
        "</details>",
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
    return markdown


def comprehensive_html(folder, findings, vulnerabilities, inventory, errors, failed):
    def content(value):
        text = str(value)
        escaped = html.escape(text)
        if len(text) > 240:
            return (
                '<details class="long-text"><summary>'
                + html.escape(text[:100])
                + "…</summary><pre>"
                + escaped
                + "</pre></details>"
            )
        return escaped

    def table(headers, rows):
        head = "".join(
            '<th scope="col">' + html.escape(str(header)) + "</th>"
            for header in headers
        )
        body = "".join(
            "<tr>"
            + "".join("<td>" + content(value) + "</td>" for value in row)
            + "</tr>"
            for row in rows
        )
        return (
            '<div class="table-wrap" tabindex="0"><table><thead><tr>'
            + head
            + "</tr></thead><tbody>"
            + body
            + "</tbody></table></div>"
        )

    try:
        sbom = json.loads((folder / "sbom.cdx.json").read_text())
    except (OSError, ValueError):
        sbom = {}
    components = sbom.get("components", []) if isinstance(sbom, dict) else []
    unknown = [p for p in inventory if p.get("license") == "UNKNOWN"]
    issue_count = len(findings) + len(vulnerabilities) + len(unknown)
    parts = [
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'"><title>Kiroku CodeScan</title><style>body{font:15px/1.6 system-ui;color:#292a2e;background:white;max-width:900px;margin:28px auto;padding:0 20px}h1{font-size:26px;margin:0 0 12px}h2{font-size:18px;margin:20px 0 8px}a{color:#1868db}p{margin:10px 0}.status{padding:12px 16px;background:#e9f2fe;border-radius:12px}.failed{background:#fbe9ec}.table-wrap{max-height:340px;overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:8px;border-bottom:1px solid #e4e2e7;text-align:left;overflow-wrap:anywhere;vertical-align:top}pre{white-space:pre-wrap;overflow-wrap:anywhere}details{margin:10px 0}summary{cursor:pointer;color:#1868db;padding:4px 0}small{color:#60646c}.long-text pre{max-height:180px;overflow:auto}.evidence{border-top:1px solid #e4e2e7;padding-top:10px;margin-top:18px}:focus-visible{outline:2px solid #1868db;outline-offset:3px}</style><h1>Kiroku CodeScan</h1>'
    ]
    parts.append(
        '<p class="status'
        + (" failed" if failed else "")
        + '"><strong>'
        + ("FAIL" if failed else "PASS")
        + "</strong> — "
        + (
            f"{issue_count} security/license findings · {len(errors)} scan errors."
            if failed
            else "No security findings. All scans completed."
        )
        + "</p>"
    )
    parts.append(
        table(
            ["Check", "Issues"],
            [
                ["Source analysis (SAST)", len(findings)],
                ["Dependency vulnerabilities (SCA)", len(vulnerabilities)],
                ["OSS / unknown licenses", len(unknown)],
                ["Scanner / coverage errors", len(errors)],
            ],
        )
    )
    parts.append(
        f"<p><strong>{len(inventory)} {'dependency' if len(inventory) == 1 else 'dependencies'} checked.</strong> Package and SBOM entries are inventory records.</p>"
    )
    if failed:
        rows = []
        for finding in findings:
            extra = finding.get("extra", {})
            rows.append(
                [
                    "SAST",
                    extra.get("severity", ""),
                    str(finding.get("path", ""))
                    + ":"
                    + str(finding.get("start", {}).get("line", "")),
                    extra.get("message", ""),
                    finding.get("check_id", ""),
                ]
            )
        for vuln in vulnerabilities:
            rows.append(
                [
                    "SCA",
                    vuln.get("Severity", ""),
                    vuln.get("PkgName", "") + " " + vuln.get("InstalledVersion", ""),
                    vuln.get("VulnerabilityID", "")
                    + " — "
                    + (vuln.get("Title") or vuln.get("Description", "")),
                    "Fixed in " + vuln.get("FixedVersion", "not listed"),
                ]
            )
        rows += [
            [
                "OSS",
                "Unknown license",
                p["name"] + " " + p["version"],
                "Review declared license metadata.",
                "",
            ]
            for p in unknown
        ]
        rows += [
            [
                "Scanner",
                "Error",
                "Coverage / execution",
                error,
                "Rerun or repair the failed scan.",
            ]
            for error in errors
        ]
        parts += [
            "<h2>Action required</h2>",
            table(
                ["Category", "Severity", "Location", "Finding", "Reference / fix"], rows
            ),
        ]
    parts.append(
        '<details class="evidence"><summary>Audit evidence — inventory, SBOM & raw exports</summary>'
    )
    parts += [
        f"<details><summary>Package and license inventory ({len(inventory)})</summary>",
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
        "</details>",
    ]
    parts += [
        f"<details><summary>Software bill of materials · CycloneDX ({len(components)})</summary>",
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
        "</details>",
    ]
    parts.append("<details><summary>Embedded raw exports</summary>")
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
    parts.append(
        "</details><details><summary>Scope & policy</summary><p>All finding severities and unknown licenses block the gate. Locked development and platform dependencies are included. Model weights and system FFmpeg are outside this scan. License metadata is an inventory, not a legal compatibility determination. All findings and raw evidence remain in this file.</p></details></details></html>"
    )
    return "".join(parts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--gate", action="store_true")
    parser.add_argument(
        "--publish-summary",
        action="store_true",
        help="Explicitly publish this scan to the Actions step summary.",
    )
    args = parser.parse_args()
    if args.gate:
        try:
            gate = json.loads((args.reports / "gate.json").read_text())
            return int(bool(gate["failed"]))
        except (OSError, ValueError, KeyError):
            print("Security gate unavailable: report generation did not complete.")
            return 1
    summary = os.environ.get("GITHUB_STEP_SUMMARY") if args.publish_summary else None
    if args.publish_summary and not summary:
        parser.error("--publish-summary requires GITHUB_STEP_SUMMARY.")
    markdown = build(args.reports)
    print(markdown)
    if summary:
        Path(summary).write_text(markdown, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
