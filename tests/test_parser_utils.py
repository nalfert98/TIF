"""
Unit tests for parser_utils – dollar extraction, date extraction,
keyword detection, impact features, and financing flags.
"""

import sys
from pathlib import Path

# Ensure the project root is on the path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from parser_utils import (
    extract_dollar_amounts,
    extract_dates,
    contains_tif_keyword,
    contains_finance_keyword,
    is_tif_candidate,
    detect_impact_features,
    detect_financing_flags,
    extract_amount_near_keyword,
    extract_date_near_keyword,
    extract_matched_keywords,
    classify_project_type,
    normalize_status,
)


# ---------------------------------------------------------------------------
# extract_dollar_amounts
# ---------------------------------------------------------------------------

class TestExtractDollarAmounts:
    def test_simple_amount(self):
        results = extract_dollar_amounts("The total cost is $1,234,567.")
        assert len(results) == 1
        assert results[0][0] == 1_234_567.0

    def test_millions(self):
        results = extract_dollar_amounts("The project is valued at $4.5 million.")
        assert len(results) == 1
        assert results[0][0] == 4_500_000.0

    def test_billions(self):
        results = extract_dollar_amounts("City budget is $1.2 billion.")
        assert len(results) == 1
        assert results[0][0] == 1_200_000_000.0

    def test_multiple_amounts(self):
        text = "Phase I costs $10 million and Phase II costs $25 million."
        results = extract_dollar_amounts(text)
        assert len(results) == 2
        values = [r[0] for r in results]
        assert 10_000_000 in values
        assert 25_000_000 in values

    def test_no_amounts(self):
        results = extract_dollar_amounts("There are no dollar amounts here.")
        assert results == []

    def test_with_context(self):
        text = "The TIF assistance is $5,000,000 for the project."
        results = extract_dollar_amounts(text)
        assert len(results) == 1
        assert "TIF assistance" in results[0][1]

    def test_decimal_amount(self):
        results = extract_dollar_amounts("Cost: $1,234.56 per unit.")
        assert len(results) == 1
        assert results[0][0] == 1_234.56

    def test_shorthand_m(self):
        results = extract_dollar_amounts("Budget is $50M for development.")
        assert len(results) == 1
        assert results[0][0] == 50_000_000.0


# ---------------------------------------------------------------------------
# extract_dates
# ---------------------------------------------------------------------------

class TestExtractDates:
    def test_long_date(self):
        results = extract_dates("Approved on January 15, 2024 by the council.")
        assert len(results) >= 1
        assert results[0][0] == "2024-01-15"

    def test_short_date(self):
        results = extract_dates("Date: 12/31/2023")
        assert len(results) >= 1
        assert results[0][0] == "2023-12-31"

    def test_iso_date(self):
        results = extract_dates("Start date: 2025-06-01.")
        assert len(results) >= 1
        assert results[0][0] == "2025-06-01"

    def test_no_dates(self):
        results = extract_dates("No dates in this text.")
        assert results == []

    def test_abbreviated_month(self):
        results = extract_dates("Filed on Mar 5, 2024.")
        assert len(results) >= 1
        assert results[0][0] == "2024-03-05"


# ---------------------------------------------------------------------------
# Keyword detection
# ---------------------------------------------------------------------------

class TestKeywordDetection:
    def test_tif_keyword_present(self):
        assert contains_tif_keyword("This is about Tax Increment Financing.")

    def test_tif_keyword_absent(self):
        assert not contains_tif_keyword("This is about property taxes.")

    def test_tif_keyword_case_insensitive(self):
        assert contains_tif_keyword("TIRZ #5 was approved.")

    def test_finance_keyword(self):
        assert contains_finance_keyword("The debt service coverage is 1.5x.")

    def test_tif_candidate_true(self):
        text = "The TIF district will issue bonds for the project cost of $10M."
        assert is_tif_candidate(text, window_size=200)

    def test_tif_candidate_false(self):
        text = "The city council discussed parks and recreation."
        assert not is_tif_candidate(text, window_size=200)


# ---------------------------------------------------------------------------
# Impact feature detection
# ---------------------------------------------------------------------------

class TestDetectImpactFeatures:
    def test_affordable_housing(self):
        features = detect_impact_features("The project includes affordable housing units.")
        assert features["affordable_housing"] is True
        assert features["environmental_brownfield"] is False

    def test_brownfield(self):
        features = detect_impact_features("Environmental remediation of a brownfield site.")
        assert features["environmental_brownfield"] is True

    def test_jobs(self):
        features = detect_impact_features("Local hiring requirements and job creation goals.")
        assert features["local_hiring_jobs"] is True

    def test_community_facility(self):
        features = detect_impact_features("A new school and healthcare facility.")
        assert features["community_facility"] is True

    def test_no_impact(self):
        features = detect_impact_features("Standard commercial development.")
        assert all(v is False for v in features.values())


# ---------------------------------------------------------------------------
# Financing flag detection
# ---------------------------------------------------------------------------

class TestDetectFinancingFlags:
    def test_pay_go(self):
        flags = detect_financing_flags("The district uses a pay-as-you-go structure.")
        assert flags["pay_go"] is True

    def test_upfront_bonds(self):
        flags = detect_financing_flags("Revenue bonds will be issued upfront.")
        assert flags["upfront_bonds"] is True

    def test_private_placement(self):
        flags = detect_financing_flags("The bonds will be a private placement.")
        assert flags["private_placement"] is True

    def test_no_flags(self):
        flags = detect_financing_flags("Standard property tax collection.")
        assert all(v is False for v in flags.values())


# ---------------------------------------------------------------------------
# Proximity-based extraction
# ---------------------------------------------------------------------------

class TestProximityExtraction:
    def test_amount_near_keyword(self):
        text = "The total project cost for the development is $25,000,000."
        amount = extract_amount_near_keyword(text, "total project cost")
        assert amount == 25_000_000.0

    def test_amount_near_keyword_not_found(self):
        text = "There is no relevant keyword here. The cost is $5 million."
        amount = extract_amount_near_keyword(text, "TIF assistance")
        assert amount is None

    def test_date_near_keyword(self):
        text = "The commencement date is January 1, 2025 for the project."
        dt = extract_date_near_keyword(text, "commencement")
        assert dt == "2025-01-01"


# ---------------------------------------------------------------------------
# Other utilities
# ---------------------------------------------------------------------------

class TestClassifyProjectType:
    def test_mixed_use(self):
        assert classify_project_type("A mixed-use development with retail.") == "mixed_use"

    def test_hotel(self):
        assert classify_project_type("A new 200-room hotel.") == "hospitality"

    def test_unknown(self):
        assert classify_project_type("A general project.") is None


class TestNormalizeStatus:
    def test_active(self):
        assert normalize_status("Active") == "active"

    def test_pending(self):
        assert normalize_status("Pending Approval") == "pending_approval"

    def test_expired(self):
        assert normalize_status("Expired") == "expiring"

    def test_none(self):
        assert normalize_status(None) == "unknown"

    def test_unknown_value(self):
        assert normalize_status("something_random") == "unknown"


class TestExtractMatchedKeywords:
    def test_finds_keywords(self):
        text = "The TIF district includes affordable housing and brownfield remediation."
        keywords = extract_matched_keywords(text)
        assert "tif district" in keywords
        assert "affordable housing" in keywords
        assert "brownfield" in keywords
