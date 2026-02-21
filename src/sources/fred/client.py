"""FRED API client wrapping the fredapi library.

Fetches economic data series and converts to FREDObservation Pydantic models.
Uses the shared retry utility for transient error handling around the
synchronous fredapi library calls.
"""

from datetime import date
from decimal import Decimal

import structlog
from fredapi import Fred

from src.core.retry import retry_sync_call
from src.models.pydantic.fred import FREDObservation

logger = structlog.get_logger(__name__)

# Target series for this project
TREASURY_SERIES = ["DGS3MO", "DGS1", "DGS2", "DGS5", "DGS10"]
DAIRY_PPI_SERIES = ["WPU023"]
FEED_COST_SERIES = ["PMAIZMTUSDM", "PSOYBUSDM", "PSMEAUSDM", "WPU012202", "WPU01830131"]
ALL_SERIES = TREASURY_SERIES + DAIRY_PPI_SERIES + FEED_COST_SERIES


class FREDClient:
    """FRED API client implementing the FREDSource protocol."""

    def __init__(self, api_key: str) -> None:
        self.fred = Fred(api_key=api_key)

    async def fetch_series(
        self, series_id: str, start_date: date, end_date: date
    ) -> list[FREDObservation]:
        """Fetch a FRED data series and return as FREDObservation list.

        Note: fredapi is synchronous, so this wraps the sync call.
        Retries on transient connection errors with exponential backoff.
        """
        try:
            series = retry_sync_call(
                self.fred.get_series,
                series_id,
                observation_start=start_date.isoformat(),
                observation_end=end_date.isoformat(),
                source_name="fred",
            )
        except ValueError:
            # fredapi raises ValueError for invalid series IDs or bad API keys
            logger.info(
                "fred_series_not_found",
                series_id=series_id,
            )
            return []
        except Exception:
            logger.error(
                "fred_fetch_failed",
                series_id=series_id,
                exc_info=True,
            )
            return []

        results: list[FREDObservation] = []
        for obs_date, value in series.items():
            # FRED uses NaN for missing values (pandas convention)
            obs_value: Decimal | None = None
            try:
                if value is not None and str(value) != "." and str(value) != "nan":
                    obs_value = Decimal(str(value))
            except Exception:
                obs_value = None

            results.append(
                FREDObservation(
                    series_id=series_id,
                    observation_date=obs_date.date() if hasattr(obs_date, "date") else obs_date,
                    value=obs_value,
                )
            )

        logger.info(
            "fred_series_fetched",
            series_id=series_id,
            record_count=len(results),
        )
        return results
