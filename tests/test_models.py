"""
Unit tests for the TIFOpportunity data model.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from models import TIFOpportunity, FIELD_DESCRIPTIONS


class TestTIFOpportunity:
    def test_defaults(self):
        opp = TIFOpportunity()
        assert opp.status == "unknown"
        assert opp.size_score == 0.0
        assert opp.source_city is None

    def test_to_dict(self):
        opp = TIFOpportunity(source_city="Chicago", district_name="Test TIF")
        d = opp.to_dict()
        assert d["source_city"] == "Chicago"
        assert d["district_name"] == "Test TIF"
        assert isinstance(d, dict)

    def test_field_names(self):
        names = TIFOpportunity.field_names()
        assert "source_city" in names
        assert "total_priority_score" in names
        assert len(names) > 40  # sanity check

    def test_field_descriptions_coverage(self):
        """Every field in TIFOpportunity should have a description."""
        names = TIFOpportunity.field_names()
        for name in names:
            assert name in FIELD_DESCRIPTIONS, f"Missing description for field: {name}"
