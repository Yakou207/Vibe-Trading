"""Close the active CSI 300 paper epoch and hand its data chain to the data-only daily run.

Writes one immutable closure record beside the pipeline state and seeds the research state from
the final cycle. The account, pipeline state, anchor and cycles are only read.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fintech_quant.clock import shanghai_now  # noqa: E402
from fintech_quant.epoch_closure import CLOSURE_NAME  # noqa: E402
from fintech_quant.execution.paper_evidence import (  # noqa: E402
    file_reference,
    verify_file_reference,
)

RESEARCH_KEYS = (
    "schema_version",
    "last_successful_as_of",
    "membership",
    "current_universe",
    "benchmark",
    "decision_report",
    "data_health",
    "manifests",
)


def close_epoch(
    state_path: Path, account_path: Path, research_state: Path, review: Path
) -> dict[str, object]:
    state = json.loads(state_path.read_text(encoding="utf-8"))
    account = json.loads(account_path.read_text(encoding="utf-8"))
    for key in ("validation_anchor", "cycle_manifest", "validation_report", "account"):
        verify_file_reference(state[key])
    if account["last_processed_date"] != state["last_successful_as_of"]:
        raise ValueError("paper account and pipeline state dates differ")
    audit = json.loads(Path(state["validation_report"]["path"]).read_text(encoding="utf-8"))
    if audit["status"] not in {"FAILED", "ELIGIBLE_FOR_REVIEW"}:
        raise ValueError(f"epoch is not ready to close: audit is {audit['status']}")
    closure = {
        "schema_version": 1,
        "kind": "csi300_paper_epoch_closure",
        "closed_at": shanghai_now().isoformat(),
        "final_as_of": state["last_successful_as_of"],
        "audit_status": audit["status"],
        "failures": audit["failures"],
        "metrics": audit["metrics"],
        "final_equity": account["nav_history"][-1]["equity"],
        "open_positions": len(account["positions"]),
        "cancelled_pending_targets": sorted(account.get("pending_targets", {})),
        "validation_anchor": state["validation_anchor"],
        "cycle_manifest": state["cycle_manifest"],
        "validation_report": state["validation_report"],
        "account": state["account"],
        "pipeline_state": file_reference(state_path),
        "review": file_reference(review),
    }
    research_state.parent.mkdir(parents=True, exist_ok=True)
    # "x": a closure record and its research chain are created once and never replaced.
    with research_state.open("x", encoding="utf-8") as handle:
        json.dump({key: state[key] for key in RESEARCH_KEYS}, handle, ensure_ascii=False, indent=2)
    with state_path.with_name(CLOSURE_NAME).open("x", encoding="utf-8") as handle:
        json.dump(closure, handle, ensure_ascii=False, indent=2, sort_keys=True)
    return closure


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state", default="data/paper/csi300_baseline/pipeline_state.json")
    parser.add_argument("--account", default="data/paper/csi300_baseline/account.json")
    parser.add_argument(
        "--research-state", default="outputs/research/csi300_daily/pipeline_state.json"
    )
    parser.add_argument("--review", required=True)
    args = parser.parse_args()
    closure = close_epoch(
        Path(args.state), Path(args.account), Path(args.research_state), Path(args.review)
    )
    for key in ("final_as_of", "audit_status", "final_equity", "open_positions"):
        print(f"{key}={closure[key]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
