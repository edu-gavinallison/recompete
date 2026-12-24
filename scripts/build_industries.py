"""Rebuild src/recompete/industries.json from USAspending's public NAICS list.

Run with: uv run python scripts/build_industries.py
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

BASE = "https://api.usaspending.gov/api/v2/references/naics/"
OUT = Path(__file__).parent.parent / "src/recompete/industries.json"


def main() -> None:
    with httpx.Client(timeout=60, transport=httpx.HTTPTransport(retries=3)) as client:

        def children(code: str) -> list[dict]:
            found = client.get(f"{BASE}{code}/" if code else BASE).raise_for_status().json()
            results = found["results"]
            return results[0].get("children", []) if code else results

        with ThreadPoolExecutor(4) as pool:
            sectors = children("")
            groups = sum(pool.map(lambda s: children(s["naics"]), sectors), [])
            codes = sum(pool.map(lambda g: children(g["naics"]), groups), [])
    labels = {i["naics"]: i["naics_description"] for i in [*sectors, *groups, *codes]}
    OUT.write_text(json.dumps(dict(sorted(labels.items())), indent=0) + "\n", "utf-8")
    print(f"{len(sectors)} sectors, {len(groups)} groups, {len(codes)} codes")


if __name__ == "__main__":
    main()
