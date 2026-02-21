"""Pydantic models for USDA NASS data with special value handling.

USDA API returns values as strings with special codes:
  (D) - Withheld to avoid disclosing individual operations
  (Z) - Less than half the rounding unit
  (NA) - Not available
  (S) - Insufficient number of operations to estimate
"""

from decimal import Decimal, InvalidOperation
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class USDASpecialValue(StrEnum):
    WITHHELD = "D"
    ZERO = "Z"
    NOT_AVAILABLE = "NA"
    SUPPRESSED = "S"


# Map raw parenthesized codes to enum values
_SPECIAL_VALUE_MAP: dict[str, USDASpecialValue] = {
    "(D)": USDASpecialValue.WITHHELD,
    "(Z)": USDASpecialValue.ZERO,
    "(NA)": USDASpecialValue.NOT_AVAILABLE,
    "(S)": USDASpecialValue.SUPPRESSED,
}


def parse_usda_value(
    raw: str,
) -> tuple[Decimal | None, USDASpecialValue | None]:
    """Parse a USDA value string to Decimal, handling special codes.

    Returns (value, special_value) tuple:
      - Normal numeric: (Decimal, None)
      - (Z): (Decimal("0"), ZERO)
      - (D), (NA), (S): (None, enum_value)
      - Unparseable: (None, None)
    """
    stripped = raw.strip()

    special = _SPECIAL_VALUE_MAP.get(stripped)
    if special is not None:
        if special == USDASpecialValue.ZERO:
            return Decimal("0"), special
        return None, special

    # Strip commas from numeric strings like "2,640,000,000"
    cleaned = stripped.replace(",", "")
    try:
        return Decimal(cleaned), None
    except InvalidOperation:
        return None, None


class USDARecord(BaseModel):
    """A single record from the USDA NASS Quick Stats API.

    Values arrive as strings that may contain commas, special codes
    or numeric data. The raw_value field holds the original string.
    The validator parses it into value and special_value fields.
    """

    model_config = ConfigDict(strict=True)

    commodity_desc: str = Field(..., description="Commodity name (e.g. MILK, CHEESE)")
    short_desc: str = Field(default="", description="Full item description from NASS")
    statisticcat_desc: str = Field(
        ..., description="Statistic category (e.g. PRODUCTION, PRICE RECEIVED)"
    )
    value: Decimal | None = Field(
        default=None, description="Parsed numeric value, None if special code"
    )
    special_value: USDASpecialValue | None = Field(
        default=None, description="Special value code if applicable"
    )
    state_name: str | None = Field(default=None, description="State name or None for national")
    year: int = Field(..., description="Reference year")
    freq_desc: str = Field(..., description="Frequency (MONTHLY, WEEKLY, ANNUAL)")
    reference_period_desc: str = Field(..., description="Period description (e.g. JAN, FEB, YEAR)")
    raw_value: str = Field(..., description="Original string value from API")
    unit_desc: str = Field(default="", description="Unit of measurement")
    source_desc: str = Field(default="SURVEY", description="Source (SURVEY or CENSUS)")

    @model_validator(mode="before")
    @classmethod
    def parse_raw_value(cls, data: dict) -> dict:  # type: ignore[type-arg]
        """Parse raw_value into value and special_value fields."""
        if not isinstance(data, dict):
            return data

        raw = data.get("raw_value")
        if raw is None:
            return data

        # Only parse if value and special_value are not already set
        if data.get("value") is not None or data.get("special_value") is not None:
            return data

        parsed_value, parsed_special = parse_usda_value(str(raw))
        data["value"] = parsed_value
        data["special_value"] = parsed_special
        return data
