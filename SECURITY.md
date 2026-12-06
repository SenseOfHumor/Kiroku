# Security checks

The `Check` workflow runs two bounded Ubuntu jobs: tests and `codescan`. No paid scanner account, API key, hosted AI scan, macOS/GPU runner, model download, or application dependency installation is needed by the scan job.

| Coverage | Scanner / source | Evidence embedded in one report |
| --- | --- | --- |
| SAST for Python, JavaScript and Actions | Semgrep Community Edition; public `p/security-audit` and `p/github-actions` rule packs | JSON, SARIF |
| SCA / known OSS vulnerabilities | Trivy, reading all registry packages in `uv.lock`, including development and platform-specific dependencies | JSON, SARIF |
| OSS inventory and declared licenses | Exact-version public PyPI metadata, fetched with a fixed HTTPS host; no package code is executed | JSON, CSV |
| Software bill of materials | Trivy CycloneDX export, enriched with available declared license metadata | CycloneDX JSON |
| Human-readable overview | Local report renderer | Actions job summary, Markdown, standalone HTML |

The tool versions and action commit SHAs are pinned; the downloaded Trivy binary is checksum-verified. Public rule packs and vulnerability databases update at scan time. Semgrep telemetry is disabled. Reports remain in this private repository's Actions artifacts rather than being uploaded to a third-party analysis dashboard.

## Read reports

Open **Actions → Check → the run**. The `CodeScan · SAST, SCA & OSS` job shows one summary, and **Artifacts** provides `kiroku-codescan-<run-id>-<attempt>`. Its ZIP contains a single `kiroku-code-scan.html`. Open that file for all findings, complete package/license inventory, SBOM, scanner/coverage health and embedded raw-evidence downloads. The HTML is not truncated; the Actions summary shows at most 100 findings per scanner. Retention is seven days. A clean run shows a short verdict and issue counts; package inventory, SBOM and raw exports are collapsed under Audit evidence. Real findings and scanner failures remain visible. Inventory records are never counted as findings.

Only the production report command with `--publish-summary` writes the Actions summary. Report builders used by tests never publish; the test step checks that its summary file is empty. Synthetic failure fixtures therefore remain test-local.

Artifacts are uploaded before the final gate, including when scanners report problems. A hard job timeout, cancellation, GitHub outage or runner failure can still prevent report upload.

The policy fails for every Semgrep finding and dependency vulnerability regardless of severity, unknown licenses, scanner failures, missing reports, metadata fetch failures, or incomplete lockfile coverage. License metadata remains an inventory, not a legal compatibility determination. This does not scan downloaded model weights, separately installed FFmpeg, containers, OS packages or every possible security flaw. Rules target shipped source and maintenance scripts; illustrative test fixtures and locally installed tool skills are excluded.

The metadata client uses HTTPX with certificate verification explicitly enabled and redirects explicitly disabled. Requests are constructed against a fixed PyPI HTTPS origin. Its pinned script dependency is installed in an isolated environment by uv; application dependencies are not installed by this scan step.

SAST/SCA here are not GitHub's paid private-repository Code Security service. SARIF files are downloadable, but are not automatically imported into the repository's Security code-scanning dashboard. No paid service was enabled.

## Runner and storage controls

- Relevant changes on `main`, pull requests, or manual dispatch only; documentation-only changes do not run CI. There are no scheduled runs.
- Push runs are restricted to `main`, so branch pushes do not duplicate PR runs.
- Superseded runs for the same PR/ref are cancelled.
- A single scan job has a ten-minute timeout; tests have a five-minute timeout. There is no runner matrix.
- No persistent Actions cache is created. Report artifacts are compressed and expire after seven days.
- Workflow credentials are read-only and are not persisted in the checkout.

GitHub currently lists Pro with $18/month of included compute usage and 1 GB of artifact storage; standard Linux 2-core compute is $0.006/minute, rounded up per job. This means the configured job timeout ceilings correspond to about $0.09 of compute per full run (15 runner minutes), before applying included usage. This is an upper-bound estimate for those two job durations, not a monthly spending cap or a guarantee against every billable overhead. Actual runs should be substantially shorter. Included compute is shared with other eligible account usage.

The workflow cannot see or enforce your account-wide billing limit with its read-only repository token. It cannot guarantee you never exhaust the account allowance. Use GitHub's account billing budget with **Stop usage when budget limit is reached** for an account-level paid-usage backstop. No billing plan, budget, payment setting or paid product was changed by this setup.

References: [included allowances](https://docs.github.com/en/billing/reference/product-usage-included), [runner rates](https://docs.github.com/en/billing/reference/actions-runner-pricing), [budget controls](https://docs.github.com/en/billing/how-tos/manage-budgets), [private-repository SARIF requirements](https://docs.github.com/en/code-security/how-tos/find-and-fix-code-vulnerabilities/integrate-with-existing-tools/upload-sarif-file).

## Local reproduction

Install Semgrep 1.188.0 and Trivy 0.77.0 separately, then:

```sh
mkdir -p reports
semgrep scan --config p/security-audit --config p/github-actions --metrics off --disable-version-check --strict --json-output reports/sast.json --sarif-output reports/sast.sarif kiroku scripts security .github
trivy fs --scanners vuln --include-dev-deps --list-all-pkgs --skip-dirs .git --skip-dirs .venv --skip-dirs .agents --skip-dirs artifacts --skip-dirs reports --format json --output reports/sca.json .
trivy convert --format sarif --output reports/sca.sarif reports/sca.json
trivy convert --format cyclonedx --output reports/sbom.cdx.json reports/sca.json
uv run --no-project --python 3.12 security/oss_inventory.py
uv run --no-project --python 3.12 python security/report.py
uv run --no-project --python 3.12 python security/report.py --gate
```

Do not add model weights, recordings, private transcripts, credentials or billing reports to Git. Generated reports are ignored locally.

## One comprehensive Actions report

Each CodeScan job publishes one artifact containing only `kiroku-code-scan.html`. Open it offline for all SAST findings, dependency CVEs, every OSS package and declared license, CycloneDX components, scanner/coverage errors and embedded downloads of the raw JSON, SARIF, CSV, SBOM and gate evidence. The Actions job summary is an overview of this same report; scanner steps do not publish separate reports. All finding severities and unknown licenses now fail the gate. No findings are suppressed to obtain a green result. Runner timeouts, concurrency cancellation, path filters and seven-day retention remain in place.
