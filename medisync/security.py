"""Input validation, sanitization, and safe formatting utilities."""

from __future__ import annotations

import html
from typing import Iterable, Tuple

import pandas as pd

from medisync.config import MAX_UPLOAD_SIZE_BYTES

REQUIRED_INVENTORY_COLUMNS: Tuple[str, ...] = (
    "Medicine",
    "Category",
    "Facility",
    "Batch",
    "Stock",
    "Minimum Stock",
    "Daily Demand",
    "Lead Time (days)",
    "Expiry Date",
    "Unit Cost (₹)",
)

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_TRUE_VALUES = {"true", "1", "yes", "y"}
_FALSE_VALUES = {"false", "0", "no", "n", ""}


def _parse_cold_chain(value: object) -> bool | None:
    """Parse common CSV boolean forms without treating the string "False" as true."""
    if isinstance(value, bool):
        return value
    if pd.isna(value):
        return False
    normalized = str(value).strip().casefold()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    return None


def escape_html(value: object) -> str:
    """Escape text for safe inclusion inside HTML blocks."""
    return html.escape("" if value is None else str(value), quote=True)


def sanitize_csv_cell(value: object) -> object:
    """Prevent spreadsheet formula injection in exported CSV cells."""
    if isinstance(value, str) and value.startswith(_FORMULA_PREFIXES):
        return "'" + value
    return value


def sanitize_dataframe_for_csv(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of the DataFrame safe for CSV download."""
    out = df.copy()
    for col in out.select_dtypes(include=["object", "string"]).columns:
        out[col] = out[col].map(sanitize_csv_cell)
    return out


def validate_uploaded_csv(raw_bytes: bytes) -> Tuple[bool, str, pd.DataFrame | None]:
    """Validate size, schema, and numeric/date bounds of an uploaded inventory CSV.

    Returns:
        Tuple of (is_valid, message, normalized_dataframe_or_none).
    """
    if not raw_bytes:
        return False, "Uploaded file is empty.", None
    if len(raw_bytes) > MAX_UPLOAD_SIZE_BYTES:
        return False, f"File exceeds the {MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB safety limit.", None

    try:
        df = pd.read_csv(pd.io.common.BytesIO(raw_bytes))
    except Exception as exc:  # noqa: BLE001 - return clean message to user
        return False, f"Could not parse CSV: {exc}", None

    missing = [col for col in REQUIRED_INVENTORY_COLUMNS if col not in df.columns]
    if missing:
        return False, f"Missing required columns: {', '.join(missing)}", None

    if df.empty:
        return False, "CSV contains headers but no inventory rows.", None

    out = df.copy()
    numeric_cols: Iterable[str] = (
        "Stock",
        "Minimum Stock",
        "Daily Demand",
        "Lead Time (days)",
        "Unit Cost (₹)",
    )
    for col in numeric_cols:
        out[col] = pd.to_numeric(out[col], errors="coerce")
        if out[col].isna().any():
            return False, f"Column '{col}' contains non-numeric values.", None
        if (out[col] < 0).any():
            return False, f"Column '{col}' cannot contain negative values.", None

    parsed_dates = pd.to_datetime(out["Expiry Date"], errors="coerce")
    if parsed_dates.isna().any():
        return False, "Column 'Expiry Date' contains invalid dates (use YYYY-MM-DD).", None
    out["Expiry Date"] = parsed_dates.dt.date

    if "Cold Chain" not in out.columns:
        out["Cold Chain"] = False
    else:
        parsed_cold_chain = out["Cold Chain"].map(_parse_cold_chain)
        if parsed_cold_chain.isna().any():
            return False, "Column 'Cold Chain' must contain true/false, yes/no, or 1/0 values.", None
        out["Cold Chain"] = parsed_cold_chain.astype(bool)

    for text_col in ("Medicine", "Category", "Facility", "Batch"):
        out[text_col] = out[text_col].astype(str).str.strip()
        if (out[text_col] == "").any():
            return False, f"Column '{text_col}' cannot contain blank values.", None

    return True, f"Validated {len(out)} batch records.", out
