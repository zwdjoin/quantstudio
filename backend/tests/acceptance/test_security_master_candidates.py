import pytest

from pfrt.datasets.security_master_candidates import (
    SecurityMasterRow, candidate_code, candidate_exchange_hint,
    match_security_candidates, summarize_matches,
)


def row(code, exchange="SSE", kind="EQUITY", name="Example", source="SSE"):
    return SecurityMasterRow(source, "snapshot-v1", source + "-row", code, exchange,
                             kind, name, "2020-01-01")


def test_file_venue_hint_cannot_create_or_override_source_identity():
    result = match_security_candidates(("sh600001", "sz600001"), (row("600001"),))
    assert result[0]["status"] == "AUTO_CONFIRMED_CURRENT_IDENTITY"
    assert result[1]["status"] == "CONFLICT"
    assert candidate_exchange_hint("sh600001") == "SSE"
    assert candidate_exchange_hint("other600001") is None
    assert candidate_code("bj920001") == "920001"


def test_same_code_across_markets_is_conflict():
    result = match_security_candidates(("sh000001",),
                                       (row("000001", "SSE"), row("000001", "SZSE")))
    assert result[0]["status"] == "AUTO_CONFIRMED_CURRENT_IDENTITY"
    assert result[0]["selected_candidate"].exchange == "SSE"
    ambiguous = match_security_candidates(("xx000001",),
                                         (row("000001", "SSE"), row("000001", "SZSE")))
    assert ambiguous[0]["status"] == "CONFLICT"


def test_same_market_type_collision_remains_conflict():
    result = match_security_candidates(("sh000001",),
                                       (row("000001", "SSE", "EQUITY"),
                                        row("000001", "SSE", "INDEX")))
    assert result[0]["status"] == "CONFLICT"


def test_name_type_or_listing_interval_conflicts_are_not_collapsed():
    result = match_security_candidates(("sh600001",),
                                       (row("600001", name="Old Name"), row("600001", name="New Name")))
    assert result[0]["status"] == "CONFLICT"


def test_historical_alias_needs_review_and_unknown_is_preserved():
    historical = SecurityMasterRow("BSE", "snapshot-v1", "map-row", "830001", "BSE",
                                   "EQUITY", "Former", "2020-01-01", historical_alias=True)
    result = match_security_candidates(("bj830001", "sz123456"), (historical,))
    assert result[0]["status"] == "MANUAL_REVIEW_HISTORICAL_ALIAS"
    assert result[1]["status"] == "UNKNOWN"


def test_invalid_master_rows_fail_closed():
    with pytest.raises(ValueError, match="SECURITY_MASTER_CODE"):
        row("123")
    with pytest.raises(ValueError, match="SECURITY_MASTER_INTERVAL"):
        SecurityMasterRow("SSE", "v1", "e1", "600001", "SSE", "EQUITY", "Bad",
                          "2020-01-01", "2019-01-01")


def test_summary_counts_market_type_and_source_only_for_confirmed_rows():
    matches = match_security_candidates(("sh600001", "sz000001", "bj000001", "xx000001"),
                                        (row("600001", "SSE"), row("000001", "SZSE"),
                                         row("000001", "BSE")))
    summary = summarize_matches(matches)
    assert summary["status_counts"] == {"AUTO_CONFIRMED_CURRENT_IDENTITY": 3, "CONFLICT": 1}
    assert summary["confirmed_by_market"] == {"BSE": 1, "SSE": 1, "SZSE": 1}
    assert summary["confirmed_by_type"] == {"EQUITY": 3}
