from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Mapping


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fintech_quant.data.historical_universe import (  # noqa: E402
    active_symbols,
    load_membership_intervals,
)
from fintech_quant.data.manifest_chain import (  # noqa: E402
    load_verified_manifest,
    load_verified_manifest_chain,
)
from fintech_quant.data.run_artifacts import sha256_file  # noqa: E402
from fintech_quant.data.symbols import normalize_a_share_symbol  # noqa: E402
from fintech_quant.epoch_closure import epoch_closed  # noqa: E402
from fintech_quant.execution.paper_evidence import load_verified_anchor  # noqa: E402


Runner = Callable[..., None]
# Matches the decision report's default tolerance for confirmed suspensions.
MAX_SUSPENDED_MEMBERS = 3
# Sina dates an evening report to the day whose post-close fetch already ran, so each daily
# statement fetch also looks back one quarter for rows the chain never held.
STATEMENT_LOOKBACK_DAYS = 92
# A collector stops starting scopes this long before the stage timeout so it can still write a
# manifest; the next attempt then resumes only the unfinished scopes instead of starting over.
COLLECTOR_TIMEOUT_MARGIN = 300


@dataclass(frozen=True)
class PipelineConfig:
    as_of: date
    state: Path
    account: Path
    membership: Path
    comparison: Path
    raw_price_root: Path
    processed_price_root: Path
    raw_factor_root: Path
    processed_factor_root: Path
    raw_action_root: Path
    processed_action_root: Path
    cycle_root: Path
    benchmark_start: date
    pnl_curve: Path | None = None
    constituent_timeout: int = 60
    stage_timeout: int = 1800
    paper_timeout: int = 600
    data_only: bool = False


@dataclass(frozen=True)
class RawStageAttempt:
    run_id: str
    manifest: Path
    needs_run: bool
    parent_argument: str | None = None
    parent_manifest: Path | None = None


@dataclass(frozen=True)
class ProcessedStageAttempt:
    run_id: str
    manifest: Path
    needs_run: bool


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run one deterministic, baseline-only CSI 300 post-close paper cycle."
    )
    parser.add_argument("--as-of", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--membership", required=True)
    parser.add_argument("--comparison", required=True)
    parser.add_argument("--pnl-curve", default=None)
    parser.add_argument("--raw-price-root", default="data/diagnostics/raw-price-runs")
    parser.add_argument(
        "--processed-price-root", default="data/diagnostics/processed-price-runs"
    )
    parser.add_argument("--raw-factor-root", default="data/diagnostics/raw-factor-runs")
    parser.add_argument(
        "--processed-factor-root", default="data/diagnostics/processed-factor-runs"
    )
    parser.add_argument(
        "--raw-action-root", default="data/diagnostics/raw-corporate-action-runs"
    )
    parser.add_argument(
        "--processed-action-root",
        default="data/diagnostics/processed-corporate-action-runs",
    )
    parser.add_argument(
        "--cycle-root", default="outputs/paper_trading/csi300_baseline/cycles"
    )
    parser.add_argument("--benchmark-start", default="2020-06-01")
    parser.add_argument("--constituent-timeout", type=int, default=60)
    parser.add_argument("--stage-timeout", type=int, default=1800)
    parser.add_argument("--paper-timeout", type=int, default=600)
    parser.add_argument(
        "--data-only",
        action="store_true",
        help="Collect and score the session for research outputs; no account, paper cycle or audit.",
    )
    args = parser.parse_args()
    config = PipelineConfig(
        as_of=date.fromisoformat(args.as_of),
        state=Path(args.state),
        account=Path(args.account),
        membership=Path(args.membership),
        comparison=Path(args.comparison),
        raw_price_root=Path(args.raw_price_root),
        processed_price_root=Path(args.processed_price_root),
        raw_factor_root=Path(args.raw_factor_root),
        processed_factor_root=Path(args.processed_factor_root),
        raw_action_root=Path(args.raw_action_root),
        processed_action_root=Path(args.processed_action_root),
        cycle_root=Path(args.cycle_root),
        benchmark_start=date.fromisoformat(args.benchmark_start),
        pnl_curve=Path(args.pnl_curve) if args.pnl_curve else None,
        constituent_timeout=args.constituent_timeout,
        stage_timeout=args.stage_timeout,
        paper_timeout=args.paper_timeout,
        data_only=args.data_only,
    )
    result = run_pipeline(config)
    for key, value in result.items():
        print(f"{key}={value}")
    return 0


def run_pipeline(config: PipelineConfig, *, runner: Runner | None = None) -> dict[str, object]:
    active_runner = runner or _run
    _require_positive_timeouts(config)
    pnl_curve = _resolve_pnl_curve(config)
    state = _load_state(config.state)
    previous_as_of = date.fromisoformat(str(state["last_successful_as_of"]))
    if config.data_only:
        if "validation_anchor" in state:
            raise ValueError("data-only runs need the research state, not the paper state")
    else:
        validation_anchor = _verified_reference(state, "validation_anchor")
        if epoch_closed(config.state):
            raise ValueError("this paper epoch is closed; start a new epoch before trading")
        _require_account_state_alignment(config.account, previous_as_of)
        evidence_parent = _active_evidence_parent(
            state,
            validation_anchor=validation_anchor,
            account=config.account,
            state_date=previous_as_of,
        )
    if config.as_of < previous_as_of:
        raise ValueError("as_of must not precede pipeline state")
    if config.as_of == previous_as_of:
        if config.data_only:
            return {"status": "already_completed", "as_of": config.as_of.isoformat()}
        _validate_completed_state(state, config)
        validation_status, validation_report = _run_validation_audit(
            config,
            anchor=validation_anchor,
            runner=active_runner,
        )
        replay_state = dict(state)
        replay_state["validation_report"] = _reference(validation_report)
        _write_state_atomic(config.state, replay_state)
        _publish_validation_report(config, validation_report)
        return {
            "status": "already_completed",
            "as_of": config.as_of.isoformat(),
            "validation_status": validation_status,
            "validation_report": str(validation_report),
        }

    parent_manifests = _verified_state_manifests(state)
    start = previous_as_of + timedelta(days=1)
    date_token = config.as_of.strftime("%Y%m%d")
    cycle_dir = config.cycle_root / config.as_of.isoformat()
    current_universe = cycle_dir / "current_universe.csv"
    benchmark = cycle_dir / "csi300_market_state.csv"
    decision_report = cycle_dir / "decision_report.json"
    data_health = cycle_dir / "data_health.json"
    targets = cycle_dir / "targets.csv"
    paper_report = cycle_dir / "paper_report.json"
    dashboard = cycle_dir / "dashboard.html"
    cycle_manifest = cycle_dir / "cycle_manifest.json"

    active_runner(
        [
            "scripts/fetch_index_universe.py",
            "--index-code",
            "000300",
            "--output",
            str(current_universe),
        ],
        timeout=config.constituent_timeout,
    )
    _validate_current_constituents(current_universe, config.membership, config.as_of)

    signal_raw, signal_processed = _price_stage(
        config,
        runner=active_runner,
        label="signal-price",
        date_token=date_token,
        start=start,
        parent=parent_manifests["signal_price"]["raw_manifest"],
        adjust="hfq",
        source="akshare-sina",
        workers=1,
    )
    execution_raw, execution_processed = _price_stage(
        config,
        runner=active_runner,
        label="execution-price",
        date_token=date_token,
        start=start,
        parent=parent_manifests["execution_price"]["raw_manifest"],
        adjust="none",
        source="akshare-tencent",
        workers=8,
    )

    active_runner(
        [
            "scripts/fetch_market_state.py",
            "--index-symbol",
            "sh000300",
            "--start",
            config.benchmark_start.isoformat(),
            "--end",
            config.as_of.isoformat(),
            "--output",
            str(benchmark),
        ],
        timeout=config.stage_timeout,
    )
    _require_file(benchmark, "benchmark")
    if not config.data_only:
        _require_next_validation_session(evidence_parent, benchmark, config.as_of)

    factor_raw, factor_processed = _factor_stage(
        config,
        runner=active_runner,
        date_token=date_token,
        start=start,
        parent=parent_manifests["factor"]["raw_manifest"],
        benchmark=benchmark,
        signal_features=signal_processed.parent / "features.csv",
    )
    action_raw, action_processed = _action_stage(
        config,
        runner=active_runner,
        date_token=date_token,
        start=start,
        parent=parent_manifests["corporate_action"]["raw_manifest"],
    )

    active_runner(
        [
            "scripts/build_daily_decision_report.py",
            "--factor-manifest",
            str(factor_processed),
            "--signal-price-manifest",
            str(signal_processed),
            "--execution-price-manifest",
            str(execution_processed),
            "--corporate-action-manifest",
            str(action_processed),
            "--benchmark",
            str(benchmark),
            "--membership",
            str(config.membership),
            "--as-of",
            config.as_of.isoformat(),
            "--output",
            str(decision_report),
            "--data-health-output",
            str(data_health),
        ],
        timeout=config.stage_timeout,
    )
    _require_file(decision_report, "daily decision report")
    if _load_json(data_health).get("passed") is not True:
        raise ValueError("daily data health did not pass")

    manifests = {
        "signal_price": _manifest_state(signal_raw, signal_processed),
        "execution_price": _manifest_state(execution_raw, execution_processed),
        "factor": _manifest_state(factor_raw, factor_processed),
        "corporate_action": _manifest_state(action_raw, action_processed),
    }
    if config.data_only:
        _write_state_atomic(
            config.state,
            {
                "schema_version": 1,
                "last_successful_as_of": config.as_of.isoformat(),
                "git_sha": _git_sha(),
                "membership": _reference(config.membership),
                "current_universe": _reference(current_universe),
                "benchmark": _reference(benchmark),
                "decision_report": _reference(decision_report),
                "data_health": _reference(data_health),
                "manifests": manifests,
            },
        )
        return {
            "status": "completed",
            "as_of": config.as_of.isoformat(),
            "state": str(config.state),
        }

    paper_command = [
        "scripts/run_post_close_daily_cycle.py",
        "--as-of",
        config.as_of.isoformat(),
        "--research-report",
        str(decision_report),
        "--features",
        str(execution_processed.parent / "daily.csv"),
        "--comparison",
        str(config.comparison),
        "--current-universe",
        str(current_universe),
        "--benchmark",
        str(benchmark),
        "--evidence-parent",
        str(evidence_parent),
        "--corporate-actions",
        str(action_processed.parent / "corporate_actions.csv"),
        "--data-health",
        str(data_health),
        "--account",
        str(config.account),
        "--targets-output",
        str(targets),
        "--paper-report",
        str(paper_report),
        "--dashboard-output",
        str(dashboard),
        "--cycle-manifest",
        str(cycle_manifest),
        "--slippage-rate",
        "0.0005",
    ]
    if pnl_curve is not None:
        paper_command.extend(["--pnl-curve", str(pnl_curve)])
    active_runner(paper_command, timeout=config.paper_timeout)
    _require_processed_account(config.account, config.as_of)
    if _load_json(cycle_manifest).get("as_of") != config.as_of.isoformat():
        raise ValueError("paper cycle manifest as_of mismatch")

    cycle_reference = _reference(cycle_manifest)
    new_state = {
        "schema_version": 1,
        "last_successful_as_of": config.as_of.isoformat(),
        "git_sha": _git_sha(),
        "validation_anchor": dict(state["validation_anchor"]),
        "membership": _reference(config.membership),
        "comparison": _reference(config.comparison),
        "current_universe": _reference(current_universe),
        "benchmark": _reference(benchmark),
        "decision_report": _reference(decision_report),
        "data_health": _reference(data_health),
        "cycle_manifest": cycle_reference,
        "evidence_parent": cycle_reference,
        "account": _reference(config.account),
        "manifests": manifests,
    }
    _write_state_atomic(config.state, new_state)
    validation_status, validation_report = _run_validation_audit(
        config,
        anchor=validation_anchor,
        runner=active_runner,
    )
    new_state["validation_report"] = _reference(validation_report)
    _write_state_atomic(config.state, new_state)
    _publish_validation_report(config, validation_report)
    return {
        "status": "completed",
        "as_of": config.as_of.isoformat(),
        "state": str(config.state),
        "cycle_manifest": str(cycle_manifest),
        "validation_status": validation_status,
        "validation_report": str(validation_report),
    }


def _resolve_pnl_curve(config: PipelineConfig) -> Path | None:
    if config.pnl_curve is not None:
        if not config.pnl_curve.is_file():
            raise ValueError(f"explicit PnL curve does not exist: {config.pnl_curve}")
        return config.pnl_curve
    sibling = config.comparison.with_name("pnl_curve.json")
    return sibling if sibling.is_file() else None


def _price_stage(
    config: PipelineConfig,
    *,
    runner: Runner,
    label: str,
    date_token: str,
    start: date,
    parent: Path,
    adjust: str,
    source: str,
    workers: int,
) -> tuple[Path, Path]:
    parent = _backfill_new_members(
        config,
        runner=runner,
        root=config.raw_price_root,
        base_run_id=f"csi300-{label}-backfill-raw-{date_token}",
        parent=parent,
        end=start - timedelta(days=1),
        collector=[
            "scripts/collect_historical_prices.py",
            "--source",
            source,
            "--adjust",
            adjust,
            "--workers",
            str(workers),
        ],
        expected_request={"adjust": adjust},
        require_rows=True,
    )
    raw_attempt = _raw_stage_attempt(
        config.raw_price_root,
        base_run_id=f"csi300-{label}-raw-{date_token}",
        append_parent=parent,
        expected_request={
            "start": start.isoformat(),
            "end": config.as_of.isoformat(),
            "adjust": adjust,
        },
        require_rows=True,
        membership_sha256=sha256_file(config.membership),
        max_empty_scopes=MAX_SUSPENDED_MEMBERS,
    )
    if raw_attempt.needs_run:
        runner(
            [
                "scripts/collect_historical_prices.py",
                "--source",
                source,
                "--membership",
                str(config.membership),
                "--start",
                start.isoformat(),
                "--end",
                config.as_of.isoformat(),
                "--run-id",
                raw_attempt.run_id,
                "--raw-root",
                str(config.raw_price_root),
                str(raw_attempt.parent_argument),
                str(raw_attempt.parent_manifest),
                "--adjust",
                adjust,
                "--workers",
                str(workers),
                *_collector_budget(config),
            ],
            timeout=config.stage_timeout,
        )
    raw_manifest = raw_attempt.manifest
    raw_payload = load_verified_manifest_chain(raw_manifest, expected_layer="raw")[-1].payload
    if not _manifest_has_rows(raw_payload):
        raise ValueError(f"raw {label} manifest contains no price rows: {raw_manifest}")
    processed_attempt = _processed_stage_attempt(
        config.processed_price_root,
        base_run_id=f"csi300-{label}-{date_token}",
        raw_manifest=raw_manifest,
    )
    if processed_attempt.needs_run:
        runner(
            [
                "scripts/build_historical_price_features.py",
                "--raw-manifest",
                str(raw_manifest),
                "--run-id",
                processed_attempt.run_id,
                "--processed-root",
                str(config.processed_price_root),
            ],
            timeout=config.stage_timeout,
        )
    processed_manifest = processed_attempt.manifest
    load_verified_manifest(processed_manifest, expected_layer="processed")
    return raw_manifest.resolve(), processed_manifest.resolve()


def _factor_stage(
    config: PipelineConfig,
    *,
    runner: Runner,
    date_token: str,
    start: date,
    parent: Path,
    benchmark: Path,
    signal_features: Path,
) -> tuple[Path, Path]:
    parent = _backfill_new_members(
        config,
        runner=runner,
        root=config.raw_factor_root,
        base_run_id=f"csi300-factor-backfill-raw-{date_token}",
        parent=parent,
        end=start - timedelta(days=1),
        collector=[
            "scripts/collect_point_in_time_factors.py",
            "--source",
            "akshare",
            "--groups",
            "fundamentals",
            "financial_statements",
            "--workers",
            "4",
        ],
    )
    raw_attempt = _raw_stage_attempt(
        config.raw_factor_root,
        base_run_id=f"csi300-factor-raw-{date_token}",
        append_parent=parent,
        expected_request={"start": start.isoformat(), "end": config.as_of.isoformat()},
        membership_sha256=sha256_file(config.membership),
    )
    if raw_attempt.needs_run:
        runner(
            [
                "scripts/collect_point_in_time_factors.py",
                "--source",
                "akshare",
                "--membership",
                str(config.membership),
                "--start",
                start.isoformat(),
                "--end",
                config.as_of.isoformat(),
                "--run-id",
                raw_attempt.run_id,
                "--raw-root",
                str(config.raw_factor_root),
                str(raw_attempt.parent_argument),
                str(raw_attempt.parent_manifest),
                "--groups",
                "fundamentals",
                "financial_statements",
                "--workers",
                "4",
                "--statement-lookback-days",
                str(STATEMENT_LOOKBACK_DAYS),
                *_collector_budget(config),
            ],
            timeout=config.stage_timeout,
        )
    raw_manifest = raw_attempt.manifest
    load_verified_manifest_chain(raw_manifest, expected_layer="raw")
    processed_attempt = _processed_stage_attempt(
        config.processed_factor_root,
        base_run_id=f"csi300-factor-{date_token}",
        raw_manifest=raw_manifest,
        material_sha256={
            "trading_calendar_sha256": sha256_file(benchmark),
            "price_features_sha256": sha256_file(signal_features),
        },
    )
    if processed_attempt.needs_run:
        runner(
            [
                "scripts/build_point_in_time_factors.py",
                "--raw-manifest",
                str(raw_manifest),
                "--trading-calendar",
                str(benchmark),
                "--run-id",
                processed_attempt.run_id,
                "--processed-root",
                str(config.processed_factor_root),
                "--capital-flow-mode",
                "price-volume-proxy",
                "--price-features",
                str(signal_features),
            ],
            timeout=config.stage_timeout,
        )
    processed_manifest = processed_attempt.manifest
    load_verified_manifest(processed_manifest, expected_layer="processed")
    return raw_manifest.resolve(), processed_manifest.resolve()


def _action_stage(
    config: PipelineConfig,
    *,
    runner: Runner,
    date_token: str,
    start: date,
    parent: Path,
) -> tuple[Path, Path]:
    parent = _backfill_new_members(
        config,
        runner=runner,
        root=config.raw_action_root,
        base_run_id=f"csi300-action-backfill-raw-{date_token}",
        parent=parent,
        end=start - timedelta(days=1),
        collector=["scripts/collect_corporate_actions.py", "--source", "akshare-sina", "--workers", "4"],
    )
    raw_attempt = _raw_stage_attempt(
        config.raw_action_root,
        base_run_id=f"csi300-action-raw-{date_token}",
        append_parent=parent,
        expected_request={"start": start.isoformat(), "end": config.as_of.isoformat()},
        membership_sha256=sha256_file(config.membership),
    )
    if raw_attempt.needs_run:
        runner(
            [
                "scripts/collect_corporate_actions.py",
                "--source",
                "akshare-sina",
                "--membership",
                str(config.membership),
                "--start",
                start.isoformat(),
                "--end",
                config.as_of.isoformat(),
                "--run-id",
                raw_attempt.run_id,
                "--raw-root",
                str(config.raw_action_root),
                str(raw_attempt.parent_argument),
                str(raw_attempt.parent_manifest),
                "--workers",
                "4",
                *_collector_budget(config),
            ],
            timeout=config.stage_timeout,
        )
    raw_manifest = raw_attempt.manifest
    load_verified_manifest_chain(raw_manifest, expected_layer="raw")
    processed_attempt = _processed_stage_attempt(
        config.processed_action_root,
        base_run_id=f"csi300-action-{date_token}",
        raw_manifest=raw_manifest,
    )
    if processed_attempt.needs_run:
        runner(
            [
                "scripts/build_corporate_actions.py",
                "--raw-manifest",
                str(raw_manifest),
                "--run-id",
                processed_attempt.run_id,
                "--processed-root",
                str(config.processed_action_root),
            ],
            timeout=config.stage_timeout,
        )
    processed_manifest = processed_attempt.manifest
    load_verified_manifest(processed_manifest, expected_layer="processed")
    return raw_manifest.resolve(), processed_manifest.resolve()


def _backfill_new_members(
    config: PipelineConfig,
    *,
    runner: Runner,
    root: Path,
    base_run_id: str,
    parent: Path,
    end: date,
    collector: list[str],
    expected_request: Mapping[str, object] | None = None,
    require_rows: bool = False,
) -> Path:
    """Append the full history of members the raw chain has not covered since its first day.

    A daily increment only fetches its own dates, so a stock that joins the index would
    otherwise reach scoring with a few rows and no indicators. Returns the new parent.
    """
    history_start, symbols = _members_missing_history(config, parent, end)
    if not symbols:
        return parent
    attempt = _raw_stage_attempt(
        root,
        base_run_id=base_run_id,
        append_parent=parent,
        expected_request={
            "start": history_start.isoformat(),
            "end": end.isoformat(),
            "symbols": list(symbols),
            **(expected_request or {}),
        },
        require_rows=require_rows,
        membership_sha256=sha256_file(config.membership),
    )
    if attempt.needs_run:
        runner(
            [
                *collector,
                "--membership",
                str(config.membership),
                "--start",
                history_start.isoformat(),
                "--end",
                end.isoformat(),
                "--run-id",
                attempt.run_id,
                "--raw-root",
                str(root),
                str(attempt.parent_argument),
                str(attempt.parent_manifest),
                *_collector_budget(config),
                "--symbols",
                *symbols,
            ],
            timeout=config.stage_timeout,
        )
    load_verified_manifest_chain(attempt.manifest, expected_layer="raw")
    return attempt.manifest.resolve()


def _collector_budget(config: PipelineConfig) -> list[str]:
    return ["--time-budget", str(max(60, config.stage_timeout - COLLECTOR_TIMEOUT_MARGIN))]


def _members_missing_history(
    config: PipelineConfig,
    parent: Path,
    end: date,
) -> tuple[date, tuple[str, ...]]:
    requests = [
        item.payload["request"]
        for item in load_verified_manifest_chain(parent, expected_layer="raw")
    ]
    history_start = min(date.fromisoformat(str(request["start"])) for request in requests)
    missing = []
    for symbol in sorted(active_symbols(load_membership_intervals(config.membership), config.as_of)):
        covered = sorted(
            (date.fromisoformat(str(request["start"])), date.fromisoformat(str(request["end"])))
            for request in requests
            if symbol in request.get("symbols", ())
        )
        reached = history_start - timedelta(days=1)
        for first, last in covered:
            if first > reached + timedelta(days=1):
                break
            reached = max(reached, last)
        if reached < end:
            missing.append(symbol)
    return history_start, tuple(missing)


def _raw_stage_attempt(
    root: Path,
    *,
    base_run_id: str,
    append_parent: Path,
    expected_request: Mapping[str, object],
    require_rows: bool = False,
    membership_sha256: str | None = None,
    max_empty_scopes: int | None = None,
) -> RawStageAttempt:
    latest_manifest: Path | None = None
    attempt = 0
    while True:
        run_id = base_run_id if attempt == 0 else f"{base_run_id}-retry-{attempt}"
        run_dir = root / run_id
        manifest = run_dir / "manifest.json"
        if not run_dir.exists():
            parent_argument = "--resume-from" if latest_manifest else "--append-from"
            return RawStageAttempt(
                run_id=run_id,
                manifest=manifest,
                needs_run=True,
                parent_argument=parent_argument,
                parent_manifest=latest_manifest or append_parent,
            )
        if manifest.is_file():
            verified = load_verified_manifest_chain(manifest, expected_layer="raw")[-1]
            request = verified.payload.get("request")
            if not isinstance(request, Mapping) or any(
                request.get(name) != value for name, value in expected_request.items()
            ):
                raise ValueError(f"existing raw retry request mismatch: {manifest}")
            scopes = verified.payload.get("scopes")
            complete = isinstance(scopes, list) and bool(scopes) and all(
                isinstance(scope, Mapping)
                and scope.get("status") in {"success", "empty", "reused"}
                for scope in scopes
            )
            has_rows = _manifest_has_rows(verified.payload)
            # A complete run is stale when the membership changed or too many scopes came back
            # empty (data not yet published); resuming from it refetches only those scopes.
            stale = (
                membership_sha256 is not None
                and request.get("membership_sha256") != membership_sha256
            ) or (
                max_empty_scopes is not None
                and _empty_artifact_count(verified.payload) > max_empty_scopes
            )
            if complete and not stale and (not require_rows or has_rows):
                return RawStageAttempt(
                    run_id=run_id,
                    manifest=manifest.resolve(),
                    needs_run=False,
                )
            restart = complete and require_rows and not has_rows
            latest_manifest = None if restart else manifest.resolve()
        attempt += 1


def _empty_artifact_count(payload: Mapping[str, object]) -> int:
    artifacts = payload.get("artifacts")
    if not isinstance(artifacts, list):
        return 0
    return sum(
        1 for artifact in artifacts if isinstance(artifact, Mapping) and artifact.get("bytes") == 0
    )


def _manifest_has_rows(payload: Mapping[str, object]) -> bool:
    artifacts = payload.get("artifacts")
    return isinstance(artifacts, list) and any(
        isinstance(artifact, Mapping)
        and isinstance(artifact.get("bytes"), int)
        and artifact["bytes"] > 0
        for artifact in artifacts
    )


def _processed_stage_attempt(
    root: Path,
    *,
    base_run_id: str,
    raw_manifest: Path,
    material_sha256: Mapping[str, str] | None = None,
) -> ProcessedStageAttempt:
    attempt = 0
    raw_sha256 = sha256_file(raw_manifest)
    required = dict(material_sha256 or {})
    while True:
        run_id = base_run_id if attempt == 0 else f"{base_run_id}-retry-{attempt}"
        run_dir = root / run_id
        manifest = run_dir / "manifest.json"
        if not run_dir.exists():
            return ProcessedStageAttempt(run_id, manifest, True)
        if manifest.is_file():
            verified = load_verified_manifest(manifest, expected_layer="processed")
            request = verified.payload.get("request")
            parent = Path(str(verified.payload.get("parent_manifest", ""))).resolve()
            material_matches = isinstance(request, Mapping) and all(
                request.get(name) == value for name, value in required.items()
            )
            if (
                isinstance(request, Mapping)
                and request.get("parent_manifest_sha256") == raw_sha256
                and parent == raw_manifest.resolve()
                and material_matches
            ):
                return ProcessedStageAttempt(run_id, manifest.resolve(), False)
        attempt += 1


def _verified_state_manifests(state: Mapping[str, object]) -> dict[str, dict[str, Path]]:
    manifests = state.get("manifests")
    if not isinstance(manifests, Mapping):
        raise ValueError("pipeline state manifests must be an object")
    result: dict[str, dict[str, Path]] = {}
    for name in ("signal_price", "execution_price", "factor", "corporate_action"):
        item = manifests.get(name)
        if not isinstance(item, Mapping):
            raise ValueError(f"pipeline state missing {name} manifests")
        raw = Path(str(item["raw_manifest"])).resolve()
        processed = Path(str(item["processed_manifest"])).resolve()
        if item.get("raw_manifest_sha256") != sha256_file(raw):
            raise ValueError(f"pipeline state {name} raw manifest hash mismatch")
        if item.get("processed_manifest_sha256") != sha256_file(processed):
            raise ValueError(f"pipeline state {name} processed manifest hash mismatch")
        load_verified_manifest_chain(raw, expected_layer="raw")
        load_verified_manifest(processed, expected_layer="processed")
        result[name] = {"raw_manifest": raw, "processed_manifest": processed}
    return result


def _verified_reference(state: Mapping[str, object], key: str) -> Path:
    value = state.get(key)
    label = key.replace("_", " ")
    if not isinstance(value, Mapping):
        raise ValueError(f"pipeline state is missing {label}")
    raw_path = value.get("path")
    if not isinstance(raw_path, str) or not raw_path:
        raise ValueError(f"pipeline state {label} path is missing")
    path = Path(raw_path).resolve()
    if not path.is_file() or value.get("sha256") != sha256_file(path):
        raise ValueError(f"pipeline state {label} hash mismatch")
    if value.get("bytes") != path.stat().st_size:
        raise ValueError(f"pipeline state {label} byte count mismatch")
    return path


def _active_evidence_parent(
    state: Mapping[str, object],
    *,
    validation_anchor: Path,
    account: Path,
    state_date: date,
) -> Path:
    anchor_payload = load_verified_anchor(validation_anchor)
    parent = (
        _verified_reference(state, "evidence_parent")
        if isinstance(state.get("evidence_parent"), Mapping)
        else _verified_reference(state, "cycle_manifest")
        if isinstance(state.get("cycle_manifest"), Mapping)
        else validation_anchor
    )
    if parent == validation_anchor:
        if anchor_payload.get("as_of") != state_date.isoformat():
            raise ValueError("active evidence parent anchor date mismatch")
        return parent

    if not isinstance(state.get("cycle_manifest"), Mapping):
        raise ValueError("active evidence parent is not the latest cycle manifest")
    latest_cycle = _verified_reference(state, "cycle_manifest")
    if parent != latest_cycle:
        raise ValueError("active evidence parent is not the latest cycle manifest")
    payload = _load_json(parent)
    if (
        payload.get("schema_version") != 2
        or payload.get("kind") != "paper_trading_cycle"
    ):
        raise ValueError("active evidence parent cycle schema is invalid")
    if payload.get("as_of") != state_date.isoformat():
        raise ValueError("active evidence parent cycle date mismatch")
    if payload.get("account_after_sha256") != sha256_file(account):
        raise ValueError("active evidence parent account hash mismatch")
    return parent


def _validate_current_constituents(current: Path, membership: Path, as_of: date) -> None:
    with current.open(encoding="utf-8", newline="") as handle:
        symbols = tuple(
            sorted(
                {
                    normalize_a_share_symbol(str(row.get("symbol", "")))
                    for row in csv.DictReader(handle)
                    if str(row.get("symbol", "")).strip()
                }
            )
        )
    expected = active_symbols(load_membership_intervals(membership), as_of)
    if len(symbols) != 300 or len(expected) != 300:
        raise ValueError(
            f"CSI 300 constituent count mismatch: fetched={len(symbols)} historical={len(expected)}"
        )
    if symbols != expected:
        missing = sorted(set(expected) - set(symbols))
        extra = sorted(set(symbols) - set(expected))
        raise ValueError(
            "current constituents differ from historical membership: "
            f"missing={missing[:3]} extra={extra[:3]}"
        )


def _require_next_validation_session(
    evidence_parent: Path,
    benchmark: Path,
    as_of: date,
) -> None:
    parent_payload = _load_json(evidence_parent)
    parent_as_of = parent_payload.get("as_of")
    if not isinstance(parent_as_of, str) or not parent_as_of:
        raise ValueError("active evidence parent as_of is missing")
    parent_date = date.fromisoformat(parent_as_of)
    with benchmark.open(encoding="utf-8", newline="") as handle:
        raw_dates = [
            date.fromisoformat(str(row["trade_date"]))
            for row in csv.DictReader(handle)
        ]
    if raw_dates != sorted(set(raw_dates)):
        raise ValueError("benchmark trading sessions must be unique and increasing")
    if parent_date not in raw_dates:
        # The audit checks every counted date against this benchmark; a gap must stop the run
        # before the account changes, not after.
        raise ValueError(
            "validation session continuity failed before paper execution: "
            f"benchmark is missing the parent session {parent_date.isoformat()}"
        )
    pending = [value for value in raw_dates if parent_date < value <= as_of]
    if pending != [as_of]:
        raise ValueError(
            "validation session continuity failed before paper execution: "
            f"parent={parent_date.isoformat()} as_of={as_of.isoformat()} "
            f"sessions={[value.isoformat() for value in pending]}"
        )


def _load_state(path: Path) -> dict[str, object]:
    payload = _load_json(path)
    if payload.get("schema_version") != 1 or not payload.get("last_successful_as_of"):
        raise ValueError("unsupported or incomplete pipeline state")
    return payload


def _validate_completed_state(state: Mapping[str, object], config: PipelineConfig) -> None:
    account = _load_json(config.account)
    if account.get("last_processed_date") != config.as_of.isoformat():
        raise ValueError("pipeline state date does not match paper account")
    reference = state.get("cycle_manifest")
    if not isinstance(reference, Mapping):
        raise ValueError("pipeline state is missing cycle manifest evidence")
    path = Path(str(reference["path"]))
    if not path.exists() or reference.get("sha256") != sha256_file(path):
        raise ValueError("pipeline state cycle manifest hash mismatch")


def _require_positive_timeouts(config: PipelineConfig) -> None:
    if min(config.constituent_timeout, config.stage_timeout, config.paper_timeout) <= 0:
        raise ValueError("pipeline timeouts must be positive")


def _require_file(path: Path, label: str) -> None:
    if not path.is_file():
        raise ValueError(f"{label} was not produced: {path}")


def _require_processed_account(path: Path, as_of: date) -> None:
    if _load_json(path).get("last_processed_date") != as_of.isoformat():
        raise ValueError("paper account did not commit the requested date")


def _require_account_state_alignment(path: Path, state_date: date) -> None:
    if not path.is_file():
        raise ValueError("paper account is missing")
    if _load_json(path).get("last_processed_date") != state_date.isoformat():
        raise ValueError("paper account and pipeline state dates differ")


def _run_validation_audit(
    config: PipelineConfig,
    *,
    anchor: Path,
    runner: Runner,
) -> tuple[str, Path]:
    output = config.cycle_root / config.as_of.isoformat() / "validation_report.json"
    runner(
        [
            "scripts/audit_csi300_paper_validation.py",
            "--anchor",
            str(anchor),
            "--cycle-root",
            str(config.cycle_root),
            "--output",
            str(output),
        ],
        timeout=config.paper_timeout,
    )
    _require_file(output, "paper validation report")
    payload = _load_json(output)
    status = str(payload.get("status", ""))
    if status not in {"NO_EVIDENCE", "COLLECTING", "FAILED", "ELIGIBLE_FOR_REVIEW"}:
        raise ValueError("paper validation report status is invalid")
    if payload.get("live_trading_authorized") is not False:
        raise ValueError("paper validation report must not authorize live trading")
    return status, output


def _publish_validation_report(
    config: PipelineConfig,
    report: Path,
) -> None:
    root_output = config.cycle_root.parent / "validation_report.json"
    _copy_file_atomic(report, root_output)
    if sha256_file(root_output) != sha256_file(report):
        raise ValueError("root validation report differs from cycle-local report")


def _manifest_state(raw: Path, processed: Path) -> dict[str, str]:
    return {
        "raw_manifest": str(raw.resolve()),
        "raw_manifest_sha256": sha256_file(raw),
        "processed_manifest": str(processed.resolve()),
        "processed_manifest_sha256": sha256_file(processed),
    }


def _reference(path: Path) -> dict[str, object]:
    return {
        "path": str(path.resolve()),
        "bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def _write_state_atomic(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        staged.write_text(
            json.dumps(dict(payload), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        _fsync_file(staged)
        os.replace(staged, path)
        _fsync_directory(path.parent)
    finally:
        staged.unlink(missing_ok=True)


def _copy_file_atomic(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    staged = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
    try:
        shutil.copyfile(source, staged)
        _fsync_file(staged)
        os.replace(staged, target)
        _fsync_directory(target.parent)
    finally:
        staged.unlink(missing_ok=True)


def _load_json(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return payload


def _fsync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def _fsync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _run(command: list[str], *, timeout: int) -> None:
    subprocess.run(
        [sys.executable, *command],
        cwd=ROOT,
        check=True,
        timeout=timeout,
    )


def _git_sha() -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


if __name__ == "__main__":
    raise SystemExit(main())
