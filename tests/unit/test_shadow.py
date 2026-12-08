from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from pares.backtest.walkforward import (
    MarketData,
    SimPair,
    WindowData,
    WindowPlan,
    WindowResult,
)
from pares.shadow import (
    ShadowError,
    _frozen_sim_pairs,
    _result_payload,
    _selection_hash,
    _write_event,
    assess_open_timing,
    fold_shadow,
    read_shadow_events,
    shadow_book_payload,
)
from pares.config.loaders import load_config
from pares.evidence import freeze_config
from pares.shadow import open_shadow, settle_shadow
from pares.stats.screen import PairResult

HOUR = 3_600_000
BASE = 1_672_531_200_000


def _pair(a: str = "A", b: str = "B") -> PairResult:
    return PairResult(
        a=a,
        b=b,
        corr=0.9,
        beta=1.0,
        beta_tls=1.0,
        beta_divergence=0.0,
        beta_divergent=False,
        flagged_for_beta=False,
        direction_dependent=False,
        eg_stat=-4.0,
        eg_p=0.01,
        reverse_eg_p=0.02,
        q=0.05,
        phi=0.9,
        phi_tstat=-4.0,
        ou_r2=0.8,
        half_life_days=3.0,
        adf_p=0.01,
        kpss_p=0.5,
        n=180,
        passed=True,
    )


def _opened(shadow_id: str = "sh-1") -> dict:
    return {
        "version": 1,
        "event": "opened",
        "id": shadow_id,
        "created_at": "2026-11-28T00:00:00+00:00",
        "plan": {
            "is_start_ms": BASE,
            "is_end_ms": BASE + 48 * HOUR,
            "oos_start_ms": BASE + 48 * HOUR,
            "oos_end_ms": BASE + 96 * HOUR,
            "is_start": "2023-01-01",
            "is_end": "2023-01-03",
            "oos_start": "2023-01-03",
            "oos_end": "2023-01-05",
            "is_days": 2,
            "oos_days": 2,
        },
        "universe": ["A", "B"],
        "selection_hash": "abc",
        "prospective": True,
        "evidence_class": "prospective",
        "frozen_pairs": [],
    }


def _window() -> WindowData:
    return WindowData(
        plan=WindowPlan(
            index=0,
            is_start_ms=BASE,
            is_end_ms=BASE + 48 * HOUR,
            oos_start_ms=BASE + 48 * HOUR,
            oos_end_ms=BASE + 96 * HOUR,
        ),
        universe=None,
        screen=None,
        shortlist=(_pair(),),
        candidates=(_pair(),),
        adv={"A": 25_000_000.0, "B": 25_000_000.0},
    )


def _result() -> WindowResult:
    return WindowResult(
        plan=_window().plan,
        symbols=2,
        selected=2,
        passed=1,
        start_equity_micro=20_000_000_000,
        end_equity_micro=19_000_000_000,
        net_micro=-1_000_000_000,
        gross_micro=-900_000_000,
        fees_micro=50_000_000,
        slippage_micro=50_000_000,
        funding_micro=0,
        funding_events=0,
        actual_funding_events=0,
        trades=0,
        entries=0,
        max_drawdown_micro=123_456_789,
        error=None,
        killed=False,
    )


def test_selection_hash_is_order_independent() -> None:
    first = _pair("A", "B")
    second = _pair("C", "D")
    assert _selection_hash((first, second), ["A", "B", "C", "D"]) == _selection_hash(
        (second, first), ["A", "B", "C", "D"]
    )
    assert _selection_hash((first,), ["A", "B"]) != _selection_hash((first,), ["A", "C"])


def test_fold_keeps_pending_and_settled_records() -> None:
    opened = _opened()
    settled = {
        "version": 1,
        "event": "settled",
        "id": "sh-1",
        "created_at": "2026-12-01T00:00:00+00:00",
        "status": "closed",
        "result": {"trades": 2, "net_usd": -1.5, "costs_usd": 3.0},
    }
    records = fold_shadow([opened, settled])
    assert records[0]["status"] == "closed"
    assert records[0]["settled"] is settled


def test_fold_rejects_settlement_without_open_and_duplicates() -> None:
    with pytest.raises(ShadowError, match="without an opening"):
        fold_shadow(
            [
                {
                    "event": "settled",
                    "id": "sh-1",
                    "status": "error",
                }
            ]
        )
    with pytest.raises(ShadowError, match="opened twice"):
        fold_shadow([_opened(), _opened()])


def test_shadow_book_jsonl_round_trip(tmp_path: Path) -> None:
    book = tmp_path / "shadow_book.jsonl"
    _write_event(book, _opened())
    _write_event(
        book,
        {
            "event": "settled",
            "id": "sh-1",
            "status": "no_trades",
            "result": {"trades": 0, "net_usd": 0.0, "costs_usd": 0.0},
        },
    )
    events = read_shadow_events(book)
    assert [event["event"] for event in events] == ["opened", "settled"]
    payload = shadow_book_payload(book)
    assert payload["summary"]["pending"] == 0
    assert payload["summary"]["completed"] == 1


def test_shadow_book_without_file_is_empty(tmp_path: Path) -> None:
    payload = shadow_book_payload(tmp_path / "missing.jsonl")
    assert payload["summary"]["entries"] == 0
    assert payload["entries"] == []


def test_rehearsals_are_quarantined_from_the_clean_totals(tmp_path: Path) -> None:
    book = tmp_path / "shadow_book.jsonl"
    clean = _opened("sh-clean")
    clean["prospective"] = True
    clean["evidence_class"] = "prospective"
    rehearsal = _opened("sh-rehearsal")
    rehearsal["prospective"] = False
    rehearsal["evidence_class"] = "rehearsal"
    _write_event(book, clean)
    _write_event(
        book,
        {
            "event": "settled",
            "id": "sh-clean",
            "status": "closed",
            "result": {"trades": 2, "net_usd": 5.0, "costs_usd": 1.0},
        },
    )
    _write_event(book, rehearsal)
    _write_event(
        book,
        {
            "event": "settled",
            "id": "sh-rehearsal",
            "status": "closed",
            "result": {"trades": 99, "net_usd": -999.0, "costs_usd": 50.0},
        },
    )
    payload = shadow_book_payload(book)
    summary = payload["summary"]
    assert summary["prospective_entries"] == 1
    assert summary["rehearsal_entries"] == 1
    assert summary["trades"] == 2
    assert summary["net_usd"] == 5.0
    assert summary["rehearsal_trades"] == 99
    assert summary["rehearsal_net_usd"] == -999.0


def test_open_timing_rejects_a_partially_observed_oos() -> None:
    plan = _window().plan
    before_oos = "2023-01-02T00:00:00+00:00"
    assert assess_open_timing(
        freeze_created_at=before_oos,
        latest_close_ms=plan.oos_start_ms,
        plan=plan,
        allow_complete=False,
    )
    with pytest.raises(ShadowError, match="out-of-sample bars"):
        assess_open_timing(
            freeze_created_at=before_oos,
            latest_close_ms=plan.oos_start_ms + HOUR,
            plan=plan,
            allow_complete=False,
        )


def test_open_timing_rejects_a_freeze_created_after_oos_start() -> None:
    plan = _window().plan
    with pytest.raises(ShadowError, match="freeze was created"):
        assess_open_timing(
            freeze_created_at="2023-01-04T00:00:00+00:00",
            latest_close_ms=plan.oos_start_ms,
            plan=plan,
            allow_complete=False,
        )


def test_open_timing_marks_a_rehearsal_without_timing_checks() -> None:
    plan = _window().plan
    assert not assess_open_timing(
        freeze_created_at="2026-11-28T00:00:00+00:00",
        latest_close_ms=plan.oos_end_ms,
        plan=plan,
        allow_complete=True,
    )


def test_open_shadow_rejects_a_window_with_observed_oos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config(Path("config"))
    freeze_config(Path("config"), tmp_path, root=cfg.root)
    # The real lake is outside the repository. Pin the latest close one bar into
    # the OOS so the test exercises the timing gate without local data.
    latest = BASE + 180 * 24 * HOUR + HOUR
    monkeypatch.setattr("pares.shadow._latest_close", lambda *args, **kwargs: latest)
    with pytest.raises(ShadowError, match="out-of-sample bars"):
        open_shadow(
            cfg,
            config_dir=Path("config"),
            start_ms=BASE,
            freeze_path=tmp_path / "freeze.json",
            book_path=tmp_path / "shadow_book.jsonl",
            days=180,
            oos_days=30,
        )


def test_open_shadow_records_a_clean_cohort_at_the_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config(Path("config"))
    freeze_config(Path("config"), tmp_path, root=cfg.root)
    start = 2_000_000_000_000  # a future IS start: the freeze below predates it

    def fake_prepare(*args, **kwargs):
        plan = kwargs["plan"].window(0)
        return [
            WindowData(
                plan=plan,
                universe=None,
                screen=None,
                shortlist=(),
                candidates=(),
                adv={},
            )
        ]

    monkeypatch.setattr("pares.shadow.prepare_windows", fake_prepare)
    monkeypatch.setattr("pares.shadow._frozen_params", lambda *args, **kwargs: [])
    monkeypatch.setattr("pares.shadow._is_digest", lambda *args, **kwargs: "is-digest")
    monkeypatch.setattr(
        "pares.shadow._latest_close",
        lambda reader, symbols, **kwargs: start + 180 * 24 * HOUR,
    )
    monkeypatch.setattr(
        "pares.shadow.load_latest_snapshot",
        lambda *args, **kwargs: type(
            "Snap", (), {"venue": "okx", "captured_ms": 1, "path": None}
        )(),
    )

    entry = open_shadow(
        cfg,
        config_dir=Path("config"),
        start_ms=start,
        freeze_path=tmp_path / "freeze.json",
        book_path=tmp_path / "shadow_book.jsonl",
        days=180,
        oos_days=30,
    )
    assert entry["prospective"] is True
    assert entry["evidence_class"] == "prospective"
    assert entry["oos_bars_at_open"] == 0
    assert entry["is_data_sha256"] == "is-digest"
    payload = shadow_book_payload(tmp_path / "shadow_book.jsonl")
    assert payload["summary"]["prospective_entries"] == 1
    assert payload["summary"]["rehearsal_entries"] == 0


def test_settle_rejects_an_unknown_cohort(tmp_path: Path) -> None:
    cfg = load_config(Path("config"))
    with pytest.raises(ShadowError, match="not found"):
        settle_shadow(
            cfg,
            config_dir=Path("config"),
            book_path=tmp_path / "missing.jsonl",
            shadow_id="sh-missing",
        )


def test_settle_keeps_a_cohort_pending_until_its_oos_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config(Path("config"))
    book = tmp_path / "shadow_book.jsonl"
    _write_event(book, _opened())
    monkeypatch.setattr(
        "pares.shadow._latest_close",
        lambda *args, **kwargs: BASE + 48 * HOUR,
    )
    result = settle_shadow(cfg, config_dir=Path("config"), book_path=book)
    assert result["settled"] == []
    assert result["pending"][0]["id"] == "sh-1"
    assert "not complete" in result["pending"][0]["reason"]
    assert [event["event"] for event in read_shadow_events(book)] == ["opened"]


def test_settle_records_a_changed_freeze_without_pnl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config(Path("config"))
    book = tmp_path / "shadow_book.jsonl"
    manifest = tmp_path / "freeze.json"
    manifest.write_text("{}", encoding="utf-8")
    _write_event(book, _opened())
    monkeypatch.setattr(
        "pares.shadow._latest_close",
        lambda *args, **kwargs: BASE + 96 * HOUR,
    )
    monkeypatch.setattr(
        "pares.shadow._verify_entry_freeze",
        lambda *args, **kwargs: (manifest, ["config changed"]),
    )
    result = settle_shadow(cfg, config_dir=Path("config"), book_path=book)
    settlement = result["settled"][0]
    assert settlement["status"] == "config_changed"
    assert settlement["error"] == "config changed"
    assert settlement["freeze_manifest"] == "freeze.json"
    assert "result" not in settlement
    assert read_shadow_events(book)[-1]["event"] == "settled"


def test_settle_records_a_freeze_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = load_config(Path("config"))
    book = tmp_path / "shadow_book.jsonl"
    _write_event(book, _opened())
    monkeypatch.setattr(
        "pares.shadow._latest_close",
        lambda *args, **kwargs: BASE + 96 * HOUR,
    )

    def missing(*args, **kwargs):
        raise ShadowError("freeze ausente")

    monkeypatch.setattr("pares.shadow._verify_entry_freeze", missing)
    result = settle_shadow(cfg, config_dir=Path("config"), book_path=book)
    settlement = result["settled"][0]
    assert settlement["status"] == "error"
    assert settlement["error"] == "freeze ausente"
    assert "freeze_manifest" not in settlement


def test_result_payload_uses_micro_drawdown() -> None:
    payload = _result_payload(_window(), _result(), [])
    assert payload["max_drawdown_usd"] == pytest.approx(123.456789)
    assert payload["net_usd"] == -1000.0
    assert payload["costs_usd"] == 100.0
    assert payload["data_sha256"]


def test_frozen_pairs_use_stored_parameters_and_detect_short_oos() -> None:
    entry = {
        "frozen_pairs": [
            {
                "a": "A",
                "b": "B",
                "beta": 1.0,
                "mu": 0.0,
                "sigma": 0.05,
                "q": 0.05,
                "half_life_is_days": 3.0,
                "adv_a": 25_000_000.0,
                "adv_b": 25_000_000.0,
            }
        ]
    }
    frame = pd.DataFrame(
        {
            "open_ts": [BASE + 48 * HOUR, BASE + 49 * HOUR],
            "open_a": [100.0, 100.0],
            "close_a": [100.0, 100.0],
            "open_b": [100.0, 100.0],
            "close_b": [100.0, 100.0],
        }
    )
    data = MarketData(frames={})
    data.pair_cache[("A", "B")] = frame
    pairs, errors = _frozen_sim_pairs(entry, _window(), data)
    assert pairs == []
    assert errors and "does not reach" in errors[0]

    long_frame = pd.DataFrame(
        {
            "open_ts": [BASE + 48 * HOUR, BASE + 49 * HOUR, BASE + 95 * HOUR],
            "open_a": [100.0, 100.0, 100.0],
            "close_a": [100.0, 100.0, 100.0],
            "open_b": [100.0, 100.0, 100.0],
            "close_b": [100.0, 100.0, 100.0],
        }
    )
    data.pair_cache[("A", "B")] = long_frame
    pairs, errors = _frozen_sim_pairs(entry, _window(), data)
    assert errors == []
    assert len(pairs) == 1
    assert isinstance(pairs[0], SimPair)
    assert pairs[0].mu == 0.0
    assert pairs[0].sigma == 0.05
