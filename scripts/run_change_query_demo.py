"""Run Phase 07 against the two existing committed fixtures and emit JSON."""

import argparse
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = {
    "demo": (
        "phase02-verification",
        "8eb4f1337e28f2a8cf4c1008590ad5e054c594d0",
        "3dc7223ce162dda97a4a5bc4397ed35bf1a46ae5",
    ),
    "scenarios": (
        "phase05-b0-verification",
        "5709cfea477aab322b288e9338ad6a54f801a4b1",
        "1e1f1cefb40fba148841fe52a74726310f3d32b1",
    ),
}
MODES = {
    "Q0": ("UNSTRUCTURED_DELTA", "LEXICAL"),
    "Q1": ("UNSTRUCTURED_DELTA", "SEMANTIC"),
    "Q2": ("UNSTRUCTURED_DELTA", "HYBRID"),
    "Q3": ("STRUCTURED_DELTA", "HYBRID"),
}


def fixture_status(path: Path) -> tuple[bytes, bytes]:
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}

    def call(*args: str) -> bytes:
        return subprocess.run(
            ["git", "--no-optional-locks", *args],
            cwd=path,
            env=env,
            timeout=15,
            capture_output=True,
            check=True,
        ).stdout

    return call("status", "--porcelain=v1"), call("show-ref")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--lexical-only", action="store_true", help="Run both query strategies with BM25."
    )
    args = parser.parse_args()
    roots = {key: ROOT / "demo_repos" / row[0] for key, row in FIXTURES.items()}
    baseline_state = {key: fixture_status(path) for key, path in roots.items()}
    configurations = (
        {"Q0": MODES["Q0"], "structured_lexical": ("STRUCTURED_DELTA", "LEXICAL")}
        if args.lexical_only
        else MODES
    )
    app = create_app(Settings(environment="test", repository_api_enabled=True, repositories=roots))
    evidence: dict[str, Any] = {}
    with TestClient(app) as client:
        for path in (
            "/api/v1/health",
            "/api/v1/info",
            "/openapi.json",
            "/docs",
            "/api/v1/repositories",
        ):
            client.get(path).raise_for_status()
        for identifier, (_, base, head) in FIXTURES.items():
            route = f"/api/v1/repositories/{identifier}"
            revisions = {"base_revision": base, "head_revision": head}
            for path in (
                "",
                "/commits?limit=2",
                f"/files?revision={head}&limit=2",
                f"/file?revision={head}&path=config%2Fauth.py",
            ):
                client.get(route + path).raise_for_status()
            for path, payload in (
                ("/compare", revisions),
                ("/documentation/ingest", {"revision": head}),
                ("/changes/analyze", revisions),
                (
                    "/retrieval/search",
                    {"revision": head, "mode": "LEXICAL", "query": "authentication"},
                ),
            ):
                client.post(route + path, json=payload).raise_for_status()
            baseline = (
                client.post(route + "/analysis/baseline", json=revisions).raise_for_status().json()
            )
            without_rules = (
                client.post(
                    route + "/analysis/baseline",
                    json=revisions | {"configuration": {"evaluate_rules": False}},
                )
                .raise_for_status()
                .json()
            )
            evidence[identifier] = {
                "baseline": baseline,
                "baseline_ids_stable": [c["candidate_id"] for c in baseline["candidates"]]
                == [c["candidate_id"] for c in without_rules["candidates"]],
                "modes": {},
            }
            for label, (strategy, mode) in configurations.items():
                response = (
                    client.post(
                        route + "/analysis/deltarag",
                        json=revisions
                        | {
                            "query_strategy": strategy,
                            "retrieval_mode": mode,
                            "top_k": 5,
                            "configuration": {"max_response_bytes": 1024 * 1024},
                        },
                    )
                    .raise_for_status()
                    .json()
                )
                if (
                    not response["preview_complete"]
                    or not response["file_analysis_preview_complete"]
                ):
                    raise RuntimeError(f"Unexpected preview truncation for {identifier} {label}")
                evidence[identifier]["modes"][label] = response
    if baseline_state != {key: fixture_status(path) for key, path in roots.items()}:
        raise RuntimeError("The demonstration fixture state changed")
    print(json.dumps(evidence, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
