"""
Bosanski formati datuma i vremena: 03.12.2026. 08:00

Djangov ugradeni `bs` lokal pise datum kao `3. decembar 2026.`, a u planu je
dogovoren brojcani format, pa ga ovdje nadjacavamo.
"""

DATE_FORMAT = "d.m.Y."
TIME_FORMAT = "H:i"
DATETIME_FORMAT = "d.m.Y. H:i"
SHORT_DATE_FORMAT = "d.m.Y."
SHORT_DATETIME_FORMAT = "d.m.Y. H:i"
YEAR_MONTH_FORMAT = "F Y."
MONTH_DAY_FORMAT = "j. F"

FIRST_DAY_OF_WEEK = 1  # ponedjeljak

# Formati koje aplikacija prihvata pri unosu.
DATE_INPUT_FORMATS = [
    "%d.%m.%Y.",
    "%d.%m.%Y",
    "%Y-%m-%d",  # sto <input type="date"> salje
]
TIME_INPUT_FORMATS = [
    "%H:%M",
    "%H:%M:%S",
]
DATETIME_INPUT_FORMATS = [
    "%d.%m.%Y. %H:%M",
    "%d.%m.%Y %H:%M",
    "%Y-%m-%dT%H:%M",  # sto <input type="datetime-local"> salje
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
]

DECIMAL_SEPARATOR = ","
THOUSAND_SEPARATOR = "."
NUMBER_GROUPING = 3
