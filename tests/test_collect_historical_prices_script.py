from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def test_collect_historical_prices_writes_immutable_symbol_artifacts(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text(
        "index_code,symbol,member_from,member_to,source,source_fetched_at\n"
        "000300,000001.SZ,2021-01-01,,csindex,2026-07-11T00:00:00+08:00\n"
        "000300,600000.SH,2021-01-01,,csindex,2026-07-11T00:00:00+08:00\n",
        encoding="utf-8",
    )
    fixture = tmp_path / "prices.json"
    fixture.write_text(
        json.dumps(
            {
                "000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)],
                "600000.SH": [_bar("600000.SH", "2026-01-02", 8.0)],
            }
        ),
        encoding="utf-8",
    )

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/collect_historical_prices.py",
            "--source",
            "fixture",
            "--fixture-input",
            str(fixture),
            "--membership",
            str(membership),
            "--start",
            "2026-01-01",
            "--end",
            "2026-01-03",
            "--run-id",
            "prices-1",
            "--raw-root",
            str(tmp_path / "raw"),
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    manifest = json.loads((tmp_path / "raw/prices-1/manifest.json").read_text(encoding="utf-8"))
    assert manifest["request"]["membership"] == str(membership.resolve())
    assert manifest["request"]["adjust"] == "qfq"
    assert len(manifest["request"]["membership_sha256"]) == 64
    assert {artifact["path"] for artifact in manifest["artifacts"]} == {
        "prices/000001.SZ.jsonl",
        "prices/600000.SH.jsonl",
    }
    assert all(scope["status"] == "success" for scope in manifest["scopes"])


def test_collect_historical_prices_resumes_completed_symbols_and_retries_failures(
    tmp_path: Path,
) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text(
        "symbol\n000001.SZ\n600000.SH\n",
        encoding="utf-8",
    )
    first_fixture = tmp_path / "first.json"
    first_fixture.write_text(
        json.dumps(
            {
                "000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)],
                "600000.SH": {"error": "temporary failure"},
            }
        ),
        encoding="utf-8",
    )
    first = _run_collect(tmp_path, membership, first_fixture, "prices-1")
    assert first.returncode == 2

    second_fixture = tmp_path / "second.json"
    second_fixture.write_text(
        json.dumps(
            {
                "000001.SZ": {"error": "must be reused"},
                "600000.SH": [_bar("600000.SH", "2026-01-02", 8.0)],
            }
        ),
        encoding="utf-8",
    )
    second = _run_collect(
        tmp_path,
        membership,
        second_fixture,
        "prices-2",
        resume_from=tmp_path / "raw/prices-1/manifest.json",
    )

    assert second.returncode == 0, second.stderr
    manifest = json.loads((tmp_path / "raw/prices-2/manifest.json").read_text(encoding="utf-8"))
    status_by_symbol = {scope["symbol"]: scope["status"] for scope in manifest["scopes"]}
    assert status_by_symbol == {"000001.SZ": "reused", "600000.SH": "success"}


def test_collect_historical_prices_stops_at_time_budget_with_a_resumable_manifest(
    tmp_path: Path,
) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n600000.SH\n", encoding="utf-8")
    fixture = tmp_path / "prices.json"
    fixture.write_text(
        json.dumps(
            {
                "000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)],
                "600000.SH": [_bar("600000.SH", "2026-01-02", 8.0)],
            }
        ),
        encoding="utf-8",
    )

    spent = _run_collect(tmp_path, membership, fixture, "prices-1", time_budget="1e-9")

    assert spent.returncode == 2
    manifest = json.loads((tmp_path / "raw/prices-1/manifest.json").read_text(encoding="utf-8"))
    assert {scope["status"] for scope in manifest["scopes"]} == {"failed"}
    assert all("time budget" in scope["error"] for scope in manifest["scopes"])

    resumed = _run_collect(
        tmp_path,
        membership,
        fixture,
        "prices-2",
        resume_from=tmp_path / "raw/prices-1/manifest.json",
        time_budget="600",
    )

    assert resumed.returncode == 0, resumed.stderr
    manifest = json.loads((tmp_path / "raw/prices-2/manifest.json").read_text(encoding="utf-8"))
    assert {scope["status"] for scope in manifest["scopes"]} == {"success"}


def test_collect_historical_prices_refetches_empty_scopes_on_resume(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n600000.SH\n", encoding="utf-8")
    first_fixture = tmp_path / "first.json"
    first_fixture.write_text(
        json.dumps({"000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)], "600000.SH": []}),
        encoding="utf-8",
    )
    first = _run_collect(tmp_path, membership, first_fixture, "prices-1")
    assert first.returncode == 0, first.stderr

    second_fixture = tmp_path / "second.json"
    second_fixture.write_text(
        json.dumps(
            {
                "000001.SZ": {"error": "must be reused"},
                "600000.SH": [_bar("600000.SH", "2026-01-02", 8.0)],
            }
        ),
        encoding="utf-8",
    )
    second = _run_collect(
        tmp_path,
        membership,
        second_fixture,
        "prices-2",
        resume_from=tmp_path / "raw/prices-1/manifest.json",
    )

    assert second.returncode == 0, second.stderr
    manifest = json.loads((tmp_path / "raw/prices-2/manifest.json").read_text(encoding="utf-8"))
    status_by_symbol = {scope["symbol"]: scope["status"] for scope in manifest["scopes"]}
    assert status_by_symbol == {"000001.SZ": "reused", "600000.SH": "success"}


def test_collect_historical_prices_limits_a_run_to_requested_members(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n600000.SH\n", encoding="utf-8")
    fixture = tmp_path / "prices.json"
    fixture.write_text(
        json.dumps({"600000.SH": [_bar("600000.SH", "2026-01-02", 8.0)]}),
        encoding="utf-8",
    )

    completed = _run_collect(tmp_path, membership, fixture, "prices-1", symbols=["600000.SH"])
    unknown = _run_collect(tmp_path, membership, fixture, "prices-2", symbols=["300750.SZ"])

    assert completed.returncode == 0, completed.stderr
    manifest = json.loads((tmp_path / "raw/prices-1/manifest.json").read_text(encoding="utf-8"))
    assert manifest["request"]["symbols"] == ["600000.SH"]
    assert [scope["symbol"] for scope in manifest["scopes"]] == ["600000.SH"]
    assert unknown.returncode != 0
    assert "not members in the requested range: 300750.SZ" in unknown.stderr


def test_collect_historical_prices_appends_a_new_raw_delta_without_reusing_scopes(
    tmp_path: Path,
) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n", encoding="utf-8")
    first_fixture = tmp_path / "first.json"
    first_fixture.write_text(
        json.dumps({"000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)]}),
        encoding="utf-8",
    )
    first = _run_collect(tmp_path, membership, first_fixture, "prices-1", adjust="hfq")
    assert first.returncode == 0, first.stderr

    child_fixture = tmp_path / "child.json"
    child_fixture.write_text(
        json.dumps({"000001.SZ": [_bar("000001.SZ", "2026-01-05", 11.0)]}),
        encoding="utf-8",
    )
    parent_manifest = tmp_path / "raw/prices-1/manifest.json"
    child = _run_collect(
        tmp_path,
        membership,
        child_fixture,
        "prices-2",
        append_from=parent_manifest,
        start="2026-01-05",
        end="2026-01-05",
        adjust="hfq",
    )

    assert child.returncode == 0, child.stderr
    manifest = json.loads((tmp_path / "raw/prices-2/manifest.json").read_text(encoding="utf-8"))
    assert manifest["parent_manifest"] == str(parent_manifest.resolve())
    assert manifest["request"]["start"] == "2026-01-05"
    assert manifest["request"]["end"] == "2026-01-05"
    assert manifest["scopes"][0]["status"] == "success"
    assert "reused_scopes=0" in child.stdout
    child_rows = (tmp_path / "raw/prices-2/prices/000001.SZ.jsonl").read_text(
        encoding="utf-8"
    )
    assert "2026-01-05" in child_rows
    assert "2026-01-02" not in child_rows


def test_collect_historical_prices_rejects_incremental_qfq_chain(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n", encoding="utf-8")
    fixture = tmp_path / "prices.json"
    fixture.write_text(
        json.dumps({"000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)]}),
        encoding="utf-8",
    )
    first = _run_collect(tmp_path, membership, fixture, "prices-1")
    assert first.returncode == 0, first.stderr

    child = _run_collect(
        tmp_path,
        membership,
        fixture,
        "prices-2",
        append_from=tmp_path / "raw/prices-1/manifest.json",
    )

    assert child.returncode != 0
    assert "qfq cannot be appended" in child.stderr


def test_collect_historical_prices_rejects_parallel_sina_runtime(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n", encoding="utf-8")

    completed = subprocess.run(
        [
            sys.executable,
            "scripts/collect_historical_prices.py",
            "--source",
            "akshare-sina",
            "--membership",
            str(membership),
            "--start",
            "2026-01-01",
            "--end",
            "2026-01-03",
            "--run-id",
            "prices-1",
            "--raw-root",
            str(tmp_path / "raw"),
            "--workers",
            "2",
        ],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode != 0
    assert "akshare-sina requires --workers 1" in completed.stderr


def test_collect_historical_prices_records_hfq_signal_adjustment(tmp_path: Path) -> None:
    membership = tmp_path / "membership.csv"
    membership.write_text("symbol\n000001.SZ\n", encoding="utf-8")
    fixture = tmp_path / "prices.json"
    fixture.write_text(
        json.dumps({"000001.SZ": [_bar("000001.SZ", "2026-01-02", 10.0)]}),
        encoding="utf-8",
    )

    completed = _run_collect(
        tmp_path,
        membership,
        fixture,
        "hfq-prices",
        adjust="hfq",
    )

    assert completed.returncode == 0, completed.stderr
    manifest = json.loads(
        (tmp_path / "raw/hfq-prices/manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["request"]["adjust"] == "hfq"


def _run_collect(
    root: Path,
    membership: Path,
    fixture: Path,
    run_id: str,
    *,
    resume_from: Path | None = None,
    append_from: Path | None = None,
    start: str = "2026-01-01",
    end: str = "2026-01-03",
    adjust: str | None = None,
    symbols: list[str] | None = None,
    time_budget: str | None = None,
) -> subprocess.CompletedProcess[str]:
    command = [
        sys.executable,
        "scripts/collect_historical_prices.py",
        "--source",
        "fixture",
        "--fixture-input",
        str(fixture),
        "--membership",
        str(membership),
        "--start",
        start,
        "--end",
        end,
        "--run-id",
        run_id,
        "--raw-root",
        str(root / "raw"),
    ]
    if resume_from is not None:
        command.extend(("--resume-from", str(resume_from)))
    if append_from is not None:
        command.extend(("--append-from", str(append_from)))
    if adjust is not None:
        command.extend(("--adjust", adjust))
    if symbols is not None:
        command.extend(("--symbols", *symbols))
    if time_budget is not None:
        command.extend(("--time-budget", time_budget))
    return subprocess.run(
        command,
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        check=False,
    )


def _bar(symbol: str, trade_date: str, close: float) -> dict[str, object]:
    return {
        "symbol": symbol,
        "trade_date": trade_date,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": 100.0,
        "amount": close * 100.0,
        "source": "fixture",
    }
