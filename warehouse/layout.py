"""The fixed 5x5 floor. Defined in code because the brief fixes it."""

COLUMNS = "ABCDE"
ROWS = range(1, 6)
TRANSFER_POINT = "A1"

# Row-major order (A1, B1, ... E1, A2, ...) so the map renders top-left to bottom-right.
ALL_CODES = [f"{col}{row}" for row in ROWS for col in COLUMNS]
STORAGE_CODES = [code for code in ALL_CODES if code != TRANSFER_POINT]  # 24 locations
TOTAL_STORAGE = len(STORAGE_CODES)


def normalize_code(value: str) -> str:
    """'  b2 ' -> 'B2'. Does not validate; check membership in STORAGE_CODES."""
    return (value or "").strip().upper()
