"""
Scoring engine for TIF Opportunity records.

Scoring rules (documented inline):

size_score (0–5):
    Based on the larger of total_development_cost and requested_public_contribution.
    - >= $100M  → 5
    - >= $50M   → 4
    - >= $20M   → 3
    - >= $5M    → 2
    - >= $1M    → 1
    - < $1M or unknown → 0

growth_score (0–5):
    Based on assessed_value_growth_rate_3yr (compound annual growth).
    - >= 10%  → 5
    - >= 7%   → 4
    - >= 5%   → 3
    - >= 3%   → 2
    - >= 1%   → 1
    - < 1% or unknown → 0

complexity_score (0–5):
    +1 for multiple revenue sources (contains "+")
    +1 for phased project
    +1 for mentions of both pay-go and upfront bonds (hybrid structure)
    +1 for private placement / direct purchase mention
    +1 if district has existing debt (layered financing)

impact_score (0–5):
    +1.25 each for: affordable_housing, local_hiring, community_facility,
    environmental_brownfield.  Capped at 5.

total_priority_score:
    0.4 * size_score + 0.3 * growth_score + 0.3 * impact_score
    + 0.1 * complexity_score (complexity is a bonus/penalty adder)
"""

from __future__ import annotations

from models import TIFOpportunity


def _clamp(val: float, lo: float = 0.0, hi: float = 5.0) -> float:
    return max(lo, min(hi, val))


def compute_size_score(opp: TIFOpportunity) -> float:
    """Score based on the larger of total development cost and public contribution."""
    amount = max(
        opp.total_development_cost or 0,
        opp.requested_public_contribution or 0,
        opp.tif_eligible_cost or 0,
    )
    if amount >= 100_000_000:
        return 5.0
    if amount >= 50_000_000:
        return 4.0
    if amount >= 20_000_000:
        return 3.0
    if amount >= 5_000_000:
        return 2.0
    if amount >= 1_000_000:
        return 1.0
    return 0.0


def compute_growth_score(opp: TIFOpportunity) -> float:
    """Score based on 3-year compound annual AV growth rate."""
    rate = opp.assessed_value_growth_rate_3yr
    if rate is None:
        return 0.0
    # rate is stored as a decimal (e.g., 0.07 for 7%)
    if rate >= 0.10:
        return 5.0
    if rate >= 0.07:
        return 4.0
    if rate >= 0.05:
        return 3.0
    if rate >= 0.03:
        return 2.0
    if rate >= 0.01:
        return 1.0
    return 0.0


def compute_complexity_score(opp: TIFOpportunity) -> float:
    """Score based on financing complexity indicators."""
    score = 0.0
    # Multiple revenue sources (look for "+" in revenue_sources)
    if opp.revenue_sources and "+" in opp.revenue_sources:
        score += 1.0
    # Phased project
    if opp.project_phasing:
        score += 1.0
    # Hybrid financing: both pay-go and upfront bonds mentioned
    if opp.mentions_pay_go and opp.mentions_upfront_bonds:
        score += 1.0
    # Private placement / direct purchase
    if opp.mentions_private_placement_or_direct_purchase:
        score += 1.0
    # Existing TIF debt (layered financing)
    if opp.existing_tif_debt_outstanding and opp.existing_tif_debt_outstanding > 0:
        score += 1.0
    return _clamp(score)


def compute_impact_score(opp: TIFOpportunity) -> float:
    """Score based on social impact indicators (1.25 per indicator, max 5)."""
    score = 0.0
    if opp.has_affordable_housing_component:
        score += 1.25
    if opp.has_local_hiring_or_jobs_targets:
        score += 1.25
    if opp.has_community_facility:
        score += 1.25
    if opp.environmental_or_brownfield_remediation:
        score += 1.25
    return _clamp(score)


def compute_total_priority_score(opp: TIFOpportunity) -> float:
    """
    Weighted combination:
      0.4 * size + 0.3 * growth + 0.3 * impact + 0.1 * complexity (bonus)
    """
    return round(
        0.4 * opp.size_score
        + 0.3 * opp.growth_score
        + 0.3 * opp.impact_score
        + 0.1 * opp.complexity_score,
        2,
    )


def score_opportunity(opp: TIFOpportunity) -> TIFOpportunity:
    """Compute all scores and set them on the opportunity. Returns the same object."""
    opp.size_score = compute_size_score(opp)
    opp.growth_score = compute_growth_score(opp)
    opp.complexity_score = compute_complexity_score(opp)
    opp.impact_score = compute_impact_score(opp)
    opp.total_priority_score = compute_total_priority_score(opp)
    return opp
