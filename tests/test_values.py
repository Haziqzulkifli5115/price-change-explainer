import datetime as dt
from decimal import Decimal

import pytest

from pcx.remarks import contradicts, quality
from pcx.values import code6, excel_date, excel_price, price_unit, sap_number, tcurr_date


def test_sap_numbers():
    assert sap_number("1.000") == 1000
    assert sap_number("3,45-") == Decimal("-3.45")
    assert sap_number("61,6005") == Decimal("61.6005")
    assert sap_number("") is None


def test_tcurr_inverted_date():
    assert tcurr_date("79738998") == dt.date(2026, 10, 1)


def test_codes_and_dates():
    assert code6("000000000000200001") == "200001"
    assert code6(100005) == "100005"
    assert excel_date("01/10/2025") == dt.date(2025, 10, 1)  # day first
    assert excel_date("01-Jan-27") == dt.date(2027, 1, 1)
    assert excel_date(dt.datetime(2026, 1, 1)) == dt.date(2026, 1, 1)


def test_prices_and_units():
    assert excel_price("MYR 1.15") == Decimal("1.15")
    assert excel_price(0.1268) == Decimal("0.1268")
    with pytest.raises(ValueError):
        excel_price("=HYPERLINK(\"http://x\")")  # a formula is data, never evaluated
    assert price_unit("pc") == 1 and price_unit(1000) == 1000 and price_unit(None) is None


def test_remark_quality():
    assert quality(None) == "blank" and quality("-") == "blank"
    assert quality("price up") == "vague" and quality("TBC") == "vague"
    assert quality("Aluminium price increase ?") == "doubtful"
    assert quality("gaji min naik, labour cost up") == "ok"
    assert contradicts("Volume discount", "up") and contradicts("increase", "down")
    assert not contradicts("Copper price up", "up")
