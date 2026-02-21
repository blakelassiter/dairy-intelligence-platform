"""USDA value parsing utilities.

Handles USDA special value codes and comma-formatted numeric strings.
Re-exports the parse_usda_value function from the Pydantic models module
for backward compatibility but also provides it as a standalone utility.
"""

from decimal import Decimal

from src.models.pydantic.usda import USDASpecialValue

# Map raw parenthesized codes to enum values
_SPECIAL_VALUE_MAP: dict[str, USDASpecialValue] = {
    "(D)": USDASpecialValue.WITHHELD,
    "(Z)": USDASpecialValue.ZERO,
    "(NA)": USDASpecialValue.NOT_AVAILABLE,
    "(S)": USDASpecialValue.SUPPRESSED,
}


def parse_usda_value(
    raw_value: str,
) -> tuple[Decimal | None, USDASpecialValue | None]:
    """Parse a USDA value string to Decimal, handling special codes.

    Returns (value, special_value) tuple:
      - Normal numeric: (Decimal, None)
      - (Z): (Decimal("0"), ZERO)
      - (D), (NA), (S): (None, enum_value)
      - Truly unparseable: raises ValueError
    """
    stripped = raw_value.strip()

    special = _SPECIAL_VALUE_MAP.get(stripped)
    if special is not None:
        if special == USDASpecialValue.ZERO:
            return Decimal("0"), special
        return None, special

    # Strip commas from numeric strings like "2,640,000,000"
    cleaned = stripped.replace(",", "")
    if not cleaned:
        raise ValueError(f"Empty value after stripping: {raw_value!r}")

    try:
        return Decimal(cleaned), None
    except Exception as exc:
        raise ValueError(f"Cannot parse USDA value: {raw_value!r}") from exc
