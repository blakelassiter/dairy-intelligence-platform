"""Unit tests for signal model backtest logic."""

from datetime import date
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.api.dependencies import get_db_session, get_redis

# ---------------------------------------------------------------------------
# Signal scoring helpers (replicate SQL logic in Python for verification)
# ---------------------------------------------------------------------------


def score_3_condition(buy: int, wait: int) -> tuple[str, float]:
    """Replicate the 3-condition scoring logic from signal_backtest.sql."""
    if buy == 3:
        return ("BUY", 0.90)
    if buy == 2:
        if wait == 0:
            return ("BUY", 0.70)
        return ("BUY", 0.55)
    if wait == 3:
        return ("SELL", 0.90)
    if wait == 2:
        if buy == 0:
            return ("SELL", 0.70)
        return ("SELL", 0.55)
    return ("WAIT", 0.50)


def score_4_condition(buy: int, wait: int) -> tuple[str, float]:
    """Replicate the 4-condition scoring logic from signal_backtest.sql."""
    if buy >= 3:
        if buy == 4:
            return ("BUY", 0.95)
        if wait == 0:
            return ("BUY", 0.85)
        return ("BUY", 0.70)
    if buy == 2 and wait <= 1:
        if wait == 0:
            return ("BUY", 0.65)
        return ("BUY", 0.55)
    if wait >= 3:
        if wait == 4:
            return ("SELL", 0.95)
        if buy == 0:
            return ("SELL", 0.85)
        return ("SELL", 0.70)
    if wait == 2 and buy <= 1:
        if buy == 0:
            return ("SELL", 0.65)
        return ("SELL", 0.55)
    return ("WAIT", 0.50)


def score_5_condition(buy: int, wait: int, neutral: int) -> tuple[str, float]:
    """Replicate the 5-condition scoring logic from trade_signals.sql."""
    if buy == 5:
        return ("BUY", 0.95)
    if buy == 4 and neutral == 1:
        return ("BUY", 0.90)
    if buy == 4 and wait == 1:
        return ("BUY", 0.80)
    if buy == 3 and neutral == 2:
        return ("BUY", 0.75)
    if buy == 3 and neutral == 1 and wait == 1:
        return ("BUY", 0.65)
    if wait == 5:
        return ("SELL", 0.95)
    if wait == 4 and neutral == 1:
        return ("SELL", 0.90)
    if wait == 4 and buy == 1:
        return ("SELL", 0.80)
    if wait == 3 and neutral == 2:
        return ("SELL", 0.75)
    if wait == 3 and neutral == 1 and buy == 1:
        return ("SELL", 0.65)
    if wait == 3 and buy == 2:
        return ("SELL", 0.55)
    if buy == 2 and wait == 0:
        return ("BUY", 0.50)
    if wait == 2 and buy == 0:
        return ("SELL", 0.50)
    return ("WAIT", 0.50)


# ---------------------------------------------------------------------------
# 3-condition scoring tests
# ---------------------------------------------------------------------------


class TestThreeConditionScoring:
    """Test 3-condition model scoring logic."""

    def test_three_buy(self) -> None:
        direction, conf = score_3_condition(buy=3, wait=0)
        assert direction == "BUY"
        assert conf == 0.90

    def test_two_buy_no_wait(self) -> None:
        direction, conf = score_3_condition(buy=2, wait=0)
        assert direction == "BUY"
        assert conf == 0.70

    def test_two_buy_one_wait(self) -> None:
        direction, conf = score_3_condition(buy=2, wait=1)
        assert direction == "BUY"
        assert conf == 0.55

    def test_three_wait(self) -> None:
        direction, conf = score_3_condition(buy=0, wait=3)
        assert direction == "SELL"
        assert conf == 0.90

    def test_two_wait_no_buy(self) -> None:
        direction, conf = score_3_condition(buy=0, wait=2)
        assert direction == "SELL"
        assert conf == 0.70

    def test_two_wait_one_buy(self) -> None:
        direction, conf = score_3_condition(buy=1, wait=2)
        assert direction == "SELL"
        assert conf == 0.55

    def test_mixed_signals(self) -> None:
        direction, conf = score_3_condition(buy=1, wait=1)
        assert direction == "WAIT"
        assert conf == 0.50

    def test_all_neutral(self) -> None:
        direction, conf = score_3_condition(buy=0, wait=0)
        assert direction == "WAIT"
        assert conf == 0.50


# ---------------------------------------------------------------------------
# 4-condition scoring tests
# ---------------------------------------------------------------------------


class TestFourConditionScoring:
    """Test 4-condition model scoring logic."""

    def test_four_buy(self) -> None:
        direction, conf = score_4_condition(buy=4, wait=0)
        assert direction == "BUY"
        assert conf == 0.95

    def test_three_buy_no_wait(self) -> None:
        direction, conf = score_4_condition(buy=3, wait=0)
        assert direction == "BUY"
        assert conf == 0.85

    def test_three_buy_one_wait(self) -> None:
        direction, conf = score_4_condition(buy=3, wait=1)
        assert direction == "BUY"
        assert conf == 0.70

    def test_two_buy_no_wait(self) -> None:
        direction, conf = score_4_condition(buy=2, wait=0)
        assert direction == "BUY"
        assert conf == 0.65

    def test_two_buy_one_wait(self) -> None:
        direction, conf = score_4_condition(buy=2, wait=1)
        assert direction == "BUY"
        assert conf == 0.55

    def test_two_buy_two_wait_is_deadlock(self) -> None:
        direction, conf = score_4_condition(buy=2, wait=2)
        assert direction == "WAIT"
        assert conf == 0.50

    def test_four_wait(self) -> None:
        direction, conf = score_4_condition(buy=0, wait=4)
        assert direction == "SELL"
        assert conf == 0.95

    def test_three_wait_one_buy(self) -> None:
        direction, conf = score_4_condition(buy=1, wait=3)
        assert direction == "SELL"
        assert conf == 0.70

    def test_all_neutral(self) -> None:
        direction, conf = score_4_condition(buy=0, wait=0)
        assert direction == "WAIT"
        assert conf == 0.50


# ---------------------------------------------------------------------------
# 5-condition scoring tests
# ---------------------------------------------------------------------------


class TestFiveConditionScoring:
    """Test 5-condition model scoring matches current trade_signals.sql."""

    def test_five_buy(self) -> None:
        d, c = score_5_condition(buy=5, wait=0, neutral=0)
        assert d == "BUY" and c == 0.95

    def test_four_buy_one_neutral(self) -> None:
        d, c = score_5_condition(buy=4, wait=0, neutral=1)
        assert d == "BUY" and c == 0.90

    def test_four_buy_one_wait(self) -> None:
        d, c = score_5_condition(buy=4, wait=1, neutral=0)
        assert d == "BUY" and c == 0.80

    def test_three_buy_two_neutral(self) -> None:
        d, c = score_5_condition(buy=3, wait=0, neutral=2)
        assert d == "BUY" and c == 0.75

    def test_three_buy_one_each(self) -> None:
        d, c = score_5_condition(buy=3, wait=1, neutral=1)
        assert d == "BUY" and c == 0.65

    def test_three_wait_two_buy(self) -> None:
        d, c = score_5_condition(buy=2, wait=3, neutral=0)
        assert d == "SELL" and c == 0.55

    def test_two_buy_zero_wait(self) -> None:
        d, c = score_5_condition(buy=2, wait=0, neutral=3)
        assert d == "BUY" and c == 0.50

    def test_two_wait_zero_buy(self) -> None:
        d, c = score_5_condition(buy=0, wait=2, neutral=3)
        assert d == "SELL" and c == 0.50

    def test_fully_mixed(self) -> None:
        d, c = score_5_condition(buy=1, wait=1, neutral=3)
        assert d == "WAIT" and c == 0.50


# ---------------------------------------------------------------------------
# Hit/miss classification tests
# ---------------------------------------------------------------------------


def classify_hit(direction: str, ret: float | None) -> bool | None:
    """Replicate signal_backtest.sql hit classification."""
    if direction == "WAIT":
        return None
    if ret is None:
        return None
    if direction == "BUY" and ret > 0:
        return True
    return bool(direction == "SELL" and ret < 0)


class TestHitClassification:
    """Test hit/miss classification for known price movements."""

    def test_buy_with_positive_return(self) -> None:
        assert classify_hit("BUY", 1.5) is True

    def test_buy_with_negative_return(self) -> None:
        assert classify_hit("BUY", -0.8) is False

    def test_sell_with_negative_return(self) -> None:
        assert classify_hit("SELL", -2.1) is True

    def test_sell_with_positive_return(self) -> None:
        assert classify_hit("SELL", 0.3) is False

    def test_buy_with_zero_return(self) -> None:
        assert classify_hit("BUY", 0.0) is False

    def test_sell_with_zero_return(self) -> None:
        assert classify_hit("SELL", 0.0) is False

    def test_wait_excluded(self) -> None:
        assert classify_hit("WAIT", 1.5) is None

    def test_null_return_excluded(self) -> None:
        assert classify_hit("BUY", None) is None


# ---------------------------------------------------------------------------
# Confidence calibration binning tests
# ---------------------------------------------------------------------------


def confidence_bucket(score: float) -> str:
    """Bin a confidence score into a calibration bucket."""
    if score >= 0.95:
        return "0.95"
    if score >= 0.90:
        return "0.90"
    if score >= 0.85:
        return "0.85"
    if score >= 0.80:
        return "0.80"
    if score >= 0.75:
        return "0.75"
    if score >= 0.70:
        return "0.70"
    if score >= 0.65:
        return "0.65"
    if score >= 0.60:
        return "0.60"
    if score >= 0.55:
        return "0.55"
    return "0.50"


class TestConfidenceBuckets:
    """Test confidence score binning into calibration buckets."""

    @pytest.mark.parametrize(
        ("score", "expected"),
        [
            (0.50, "0.50"),
            (0.54, "0.50"),
            (0.55, "0.55"),
            (0.65, "0.65"),
            (0.70, "0.70"),
            (0.85, "0.85"),
            (0.90, "0.90"),
            (0.95, "0.95"),
        ],
    )
    def test_bucket_assignment(self, score: float, expected: str) -> None:
        assert confidence_bucket(score) == expected


# ---------------------------------------------------------------------------
# Summary aggregation tests
# ---------------------------------------------------------------------------


class TestSummaryAggregation:
    """Test hit rate and return aggregation math."""

    def test_hit_rate_calculation(self) -> None:
        hits = [True, True, False, True, False]
        rate = sum(hits) / len(hits)
        assert rate == pytest.approx(0.60)

    def test_hit_rate_excludes_nulls(self) -> None:
        outcomes = [True, True, False, None, None]
        valid = [o for o in outcomes if o is not None]
        rate = sum(valid) / len(valid) if valid else 0
        assert rate == pytest.approx(2 / 3)

    def test_improvement_delta(self) -> None:
        base_rate = 0.52
        extended_rate = 0.58
        delta = extended_rate - base_rate
        assert delta == pytest.approx(0.06)

    def test_sharpe_analog(self) -> None:
        import statistics

        returns = [1.2, -0.5, 0.8, 1.5, -0.2, 0.9]
        mean_ret = statistics.mean(returns)
        std_ret = statistics.stdev(returns)
        sharpe = mean_ret / std_ret
        assert sharpe > 0
        assert isinstance(sharpe, float)

    def test_avg_return_on_hit_vs_miss(self) -> None:
        signals = [
            {"hit": True, "ret": 1.5},
            {"hit": True, "ret": 0.8},
            {"hit": False, "ret": -1.2},
            {"hit": False, "ret": -0.5},
        ]
        hit_returns = [s["ret"] for s in signals if s["hit"]]
        miss_returns = [s["ret"] for s in signals if not s["hit"]]
        assert sum(hit_returns) / len(hit_returns) == pytest.approx(1.15)
        assert sum(miss_returns) / len(miss_returns) == pytest.approx(-0.85)


# ---------------------------------------------------------------------------
# API route tests
# ---------------------------------------------------------------------------


@pytest.fixture()
def mock_db():
    return AsyncMock()


@pytest.fixture()
def mock_redis():
    redis = AsyncMock()
    redis.ping = AsyncMock(return_value=True)
    return redis


@pytest.fixture()
def client(mock_db, mock_redis):
    app = create_app()

    async def override_db():
        yield mock_db

    async def override_redis():
        return mock_redis

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_redis] = override_redis

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def _make_result(rows):
    result = MagicMock()
    result.fetchall.return_value = rows
    return result


class TestBacktestRoutes:
    """Test backtest API endpoints."""

    def test_backtest_summary(self, client, mock_db) -> None:
        rows = [
            (
                "3-condition",
                "ALL",
                150,
                80,
                70,
                Decimal("0.650"),
                Decimal("0.5200"),
                Decimal("0.5500"),
                Decimal("0.5800"),
                Decimal("0.4500"),
                Decimal("-0.3200"),
                Decimal("0.1200"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
            ),
            (
                "5-condition",
                "ALL",
                120,
                65,
                55,
                Decimal("0.720"),
                Decimal("0.5800"),
                Decimal("0.6200"),
                Decimal("0.6500"),
                Decimal("0.5100"),
                Decimal("-0.2800"),
                Decimal("0.1800"),
                Decimal("0.0600"),
                Decimal("0.0700"),
                Decimal("0.0700"),
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/backtest")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["model_variant"] == "3-condition"
        assert data[1]["model_variant"] == "5-condition"
        assert int(data[0]["total_signals"]) == 150

    def test_backtest_summary_with_commodity_filter(self, client, mock_db) -> None:
        rows = [
            (
                "3-condition",
                "DC",
                30,
                18,
                12,
                Decimal("0.650"),
                Decimal("0.5500"),
                Decimal("0.5800"),
                Decimal("0.6000"),
                Decimal("0.4000"),
                Decimal("-0.3000"),
                Decimal("0.1000"),
                Decimal("0"),
                Decimal("0"),
                Decimal("0"),
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/backtest?commodity=DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["commodity_symbol"] == "DC"

    def test_backtest_detail(self, client, mock_db) -> None:
        rows = [
            (
                date(2025, 3, 15),
                "DC",
                "5-condition",
                "BUY",
                Decimal("0.75"),
                Decimal("18.500000"),
                Decimal("0.5400"),
                Decimal("1.2100"),
                Decimal("2.3500"),
                True,
                True,
                True,
                "contango",
                Decimal("-6.20"),
                "expanding",
                "bullish",
                "neutral",
            ),
        ]
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/backtest/DC")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 1
        assert data[0]["commodity_symbol"] == "DC"
        assert data[0]["model_variant"] == "5-condition"
        assert data[0]["signal_direction"] == "BUY"
        assert data[0]["hit_1d"] is True

    def test_backtest_detail_with_variant_filter(self, client, mock_db) -> None:
        rows = []
        mock_db.execute = AsyncMock(return_value=_make_result(rows))

        resp = client.get("/analytics/backtest/DC?model_variant=3-condition")
        assert resp.status_code == 200
        assert resp.json() == []
