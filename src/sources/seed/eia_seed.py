"""Seed data source for EIA energy prices.

Generates synthetic WTI Crude Oil and Henry Hub Natural Gas spot prices
for development and CI testing without requiring an EIA API key.
"""

import math
from datetime import date, timedelta
from decimal import Decimal

from src.sources.eia.client import EIAEnergyObservation


class SeedEIASource:
    """Generates synthetic EIA energy price data for seed mode."""

    async def fetch_energy_prices(
        self, symbol: str, start_date: date, end_date: date
    ) -> list[EIAEnergyObservation]:
        """Generate synthetic daily energy prices."""
        if symbol == "CL":
            return self._generate_crude_prices(start_date, end_date)
        elif symbol == "NG":
            return self._generate_natgas_prices(start_date, end_date)
        return []

    def _generate_crude_prices(
        self, start_date: date, end_date: date
    ) -> list[EIAEnergyObservation]:
        """Generate synthetic WTI crude oil prices ($/bbl range: 65-85)."""
        results: list[EIAEnergyObservation] = []
        current = start_date
        day_index = 0

        while current <= end_date:
            if current.weekday() < 5:  # Weekdays only
                base_price = 75.0
                seasonal = 3.0 * math.sin(2 * math.pi * day_index / 252)
                trend = 0.02 * day_index
                noise = 2.0 * math.sin(day_index * 0.7) * math.cos(day_index * 1.3)
                price = base_price + seasonal + trend + noise

                results.append(
                    EIAEnergyObservation(
                        series_id="CL",
                        period=current,
                        value=Decimal(str(round(price, 2))),
                        unit="$/bbl",
                    )
                )
            current += timedelta(days=1)
            day_index += 1

        return results

    def _generate_natgas_prices(
        self, start_date: date, end_date: date
    ) -> list[EIAEnergyObservation]:
        """Generate synthetic Henry Hub natural gas prices ($/MMBtu range: 2-5)."""
        results: list[EIAEnergyObservation] = []
        current = start_date
        day_index = 0

        while current <= end_date:
            if current.weekday() < 5:  # Weekdays only
                base_price = 3.20
                # Natural gas has strong winter seasonality
                seasonal = 0.8 * math.sin(2 * math.pi * (day_index + 90) / 252)
                noise = 0.15 * math.sin(day_index * 0.9) * math.cos(day_index * 1.1)
                price = base_price + seasonal + noise

                results.append(
                    EIAEnergyObservation(
                        series_id="NG",
                        period=current,
                        value=Decimal(str(round(price, 3))),
                        unit="$/MMBtu",
                    )
                )
            current += timedelta(days=1)
            day_index += 1

        return results
