"""
Unit tests for the scoring engine.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from models import TIFOpportunity
from scoring import (
    compute_size_score,
    compute_growth_score,
    compute_complexity_score,
    compute_impact_score,
    compute_total_priority_score,
    score_opportunity,
)


class TestSizeScore:
    def test_large_project(self):
        opp = TIFOpportunity(total_development_cost=150_000_000)
        assert compute_size_score(opp) == 5.0

    def test_medium_project(self):
        opp = TIFOpportunity(total_development_cost=25_000_000)
        assert compute_size_score(opp) == 3.0

    def test_small_project(self):
        opp = TIFOpportunity(total_development_cost=500_000)
        assert compute_size_score(opp) == 0.0

    def test_uses_max_of_cost_and_contribution(self):
        opp = TIFOpportunity(
            total_development_cost=3_000_000,
            requested_public_contribution=60_000_000,
        )
        assert compute_size_score(opp) == 4.0


class TestGrowthScore:
    def test_high_growth(self):
        opp = TIFOpportunity(assessed_value_growth_rate_3yr=0.12)
        assert compute_growth_score(opp) == 5.0

    def test_moderate_growth(self):
        opp = TIFOpportunity(assessed_value_growth_rate_3yr=0.05)
        assert compute_growth_score(opp) == 3.0

    def test_no_data(self):
        opp = TIFOpportunity()
        assert compute_growth_score(opp) == 0.0


class TestComplexityScore:
    def test_all_indicators(self):
        opp = TIFOpportunity(
            revenue_sources="property + sales + hotel",
            project_phasing="Phase I 2026, Phase II 2028",
            mentions_pay_go=True,
            mentions_upfront_bonds=True,
            mentions_private_placement_or_direct_purchase=True,
            existing_tif_debt_outstanding=5_000_000,
        )
        assert compute_complexity_score(opp) == 5.0

    def test_no_indicators(self):
        opp = TIFOpportunity()
        assert compute_complexity_score(opp) == 0.0


class TestImpactScore:
    def test_all_indicators(self):
        opp = TIFOpportunity(
            has_affordable_housing_component=True,
            has_local_hiring_or_jobs_targets=True,
            has_community_facility=True,
            environmental_or_brownfield_remediation=True,
        )
        assert compute_impact_score(opp) == 5.0

    def test_partial(self):
        opp = TIFOpportunity(
            has_affordable_housing_component=True,
            has_local_hiring_or_jobs_targets=True,
        )
        assert compute_impact_score(opp) == 2.5

    def test_none(self):
        opp = TIFOpportunity()
        assert compute_impact_score(opp) == 0.0


class TestTotalScore:
    def test_weighted_combination(self):
        opp = TIFOpportunity()
        opp.size_score = 5.0
        opp.growth_score = 4.0
        opp.impact_score = 3.0
        opp.complexity_score = 2.0
        # 0.4*5 + 0.3*4 + 0.3*3 + 0.1*2 = 2.0 + 1.2 + 0.9 + 0.2 = 4.3
        assert compute_total_priority_score(opp) == 4.3


class TestScoreOpportunity:
    def test_full_scoring(self):
        opp = TIFOpportunity(
            total_development_cost=100_000_000,
            assessed_value_growth_rate_3yr=0.08,
            has_affordable_housing_component=True,
            has_community_facility=True,
            revenue_sources="property + sales",
        )
        score_opportunity(opp)
        assert opp.size_score == 5.0
        assert opp.growth_score == 4.0
        assert opp.impact_score == 2.5
        assert opp.complexity_score == 1.0
        assert opp.total_priority_score > 0
