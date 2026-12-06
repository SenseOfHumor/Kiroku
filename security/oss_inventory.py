"""Inventory every locked OSS package without installing or executing it.

Includes the union of platform-specific and development dependencies. License
metadata comes from the matching PyPI release; missing licenses need review.
"""

import argparse
import csv
import http.client
import json
import ssl
import time
import tomllib
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path


def describe(package):
    name, version = package["name"], package["version"]
    url = (
        "https://pypi.org/pypi/"
        + urllib.parse.quote(name, safe="")
        + "/"
        + urllib.parse.quote(version, safe="")
        + "/json"
    )
    item = {
        "name": name,
        "version": version,
        "license": "UNKNOWN",
        "source": url,
        "error": None,
    }
    for attempt in range(3):
        try:
            connection = http.client.HTTPSConnection(
                "pypi.org", timeout=20, context=ssl.create_default_context()
            )
            try:
                connection.request(
                    "GET",
                    urllib.parse.urlsplit(url).path,
                    headers={"User-Agent": "Kiroku-OSS-inventory/1.0"},
                )
                response = connection.getresponse()
                if response.status != 200:
                    raise OSError(f"PyPI returned HTTP {response.status}")
                info = json.load(response)["info"]
            finally:
                connection.close()
            classifiers = [
                c.split(" :: ")[-1]
                for c in info.get("classifiers", [])
                if c.startswith("License :: ") and not c.endswith("OSI Approved")
            ]
            expression = info.get("license_expression")
            declared = info.get("license")
            item["license"] = (
                expression
                or "; ".join(classifiers)
                or (declared[:500] if declared else "UNKNOWN")
            )
            item["spdx_expression"] = expression
            return item
        except (OSError, ValueError, KeyError) as exc:
            item["error"] = str(exc)
            if attempt < 2:
                time.sleep(attempt + 1)
    return item


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lock", type=Path, default=Path("uv.lock"))
    parser.add_argument("--output", type=Path, default=Path("reports"))
    args = parser.parse_args()
    lock = tomllib.loads(args.lock.read_text())
    packages = sorted(
        (
            p
            for p in lock["package"]
            if "version" in p and p.get("source", {}).get("registry")
        ),
        key=lambda p: (p["name"], p["version"]),
    )
    with ThreadPoolExecutor(max_workers=6) as pool:
        inventory = list(pool.map(describe, packages))
    args.output.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "scope": "All registry entries in uv.lock: platform union and development dependencies",
        "packages": inventory,
    }
    (args.output / "oss-inventory.json").write_text(
        json.dumps(payload, indent=2) + "\n"
    )
    with (args.output / "oss-licenses.csv").open("w", newline="") as output:
        writer = csv.DictWriter(
            output,
            fieldnames=["name", "version", "license", "source", "error"],
            extrasaction="ignore",
        )
        writer.writeheader()
        for item in inventory:
            # Prevent spreadsheet formula interpretation of external metadata.
            writer.writerow(
                {
                    k: "'" + str(v) if str(v).startswith(("=", "+", "-", "@")) else v
                    for k, v in item.items()
                }
            )
    sbom_path = args.output / "sbom.cdx.json"
    if sbom_path.exists():
        sbom = json.loads(sbom_path.read_text())
        by_package = {
            (p["name"].lower().replace("_", "-"), p["version"]): p for p in inventory
        }
        for component in sbom.get("components", []):
            info = by_package.get(
                (component["name"].lower().replace("_", "-"), component.get("version"))
            )
            if info and not info["error"] and info["license"] != "UNKNOWN":
                component["licenses"] = (
                    [{"expression": info["spdx_expression"]}]
                    if info.get("spdx_expression")
                    else [{"license": {"name": info["license"]}}]
                )
        sbom_path.write_text(json.dumps(sbom, indent=2) + "\n")
    print(
        f"Inventoried {len(inventory)} packages; {sum(bool(p['error']) for p in inventory)} metadata errors."
    )
    return 1 if any(p["error"] for p in inventory) else 0


if __name__ == "__main__":
    raise SystemExit(main())
