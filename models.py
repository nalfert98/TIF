"""
Data models for TIF Opportunity records.

Each TIFOpportunity represents one row in the output Excel file — either a
district-level record or a project-level record (with district fields duplicated).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields, asdict
from datetime import date
from typing import Optional, List


# ---------------------------------------------------------------------------
# Field descriptions – used to auto-generate the "Field_Descriptions" sheet
# ---------------------------------------------------------------------------
FIELD_DESCRIPTIONS: dict[str, str] = {
    # Identification
    "source_city": "City or county where the TIF district is located.",
    "source_state": "U.S. state abbreviation.",
    "source_name": "Name of the portal, agency, or data source.",
    "source_url": "Top-level URL for the data source or agency.",
    "record_source_link": "Direct URL to the specific record, PDF, or dataset row.",
    # District-level
    "district_name": "Official name of the TIF district.",
    "district_id_or_guid": "Unique ID or GUID assigned by the source.",
    "program_type": "Program type: TIF, TIRZ, CRA, URA, tax allocation district, etc.",
    "status": "One of: proposed, under_study, pending_approval, active, amending, expiring, unknown.",
    "creation_date": "Date the district was created (ISO format).",
    "expiration_date": "Date the district expires (ISO format).",
    "duration_years": "Total duration of the TIF district in years.",
    "base_assessed_value": "Assessed value at district creation (dollars).",
    "current_assessed_value": "Most recent assessed value (dollars).",
    "increment_assessed_value": "Incremental assessed value above base (dollars).",
    "assessed_value_growth_rate_3yr": "Compound annual growth rate of AV over the last 3 years (decimal).",
    "increment_revenue_history": "Historical increment revenue as JSON or semicolon-separated year:amount.",
    "increment_revenue_latest_year": "Most recent year's increment revenue (dollars).",
    "existing_tif_debt_outstanding": "Total outstanding TIF debt (dollars).",
    "existing_debt_service_coverage": "Debt service coverage ratio if reported.",
    "revenue_sources": "Description of revenue sources (e.g., property tax increment only).",
    # Project-level
    "project_name": "Name of the specific project within the district.",
    "project_type": "Project category: mixed_use, infrastructure, industrial, hospitality, etc.",
    "developer_or_sponsor_name": "Developer or project sponsor name.",
    "developer_contact_info": "Contact information for the developer, if available.",
    "total_development_cost": "Total development cost (dollars).",
    "tif_eligible_cost": "Portion of cost eligible for TIF reimbursement (dollars).",
    "requested_public_contribution": "Dollar amount of requested public TIF contribution.",
    "public_contribution_type": "Type: upfront bonds, pay-as-you-go TIF note, reimbursable expenses.",
    "project_sqft_residential": "Residential square footage.",
    "project_units_residential": "Number of residential units.",
    "project_sqft_retail": "Retail square footage.",
    "project_sqft_office": "Office square footage.",
    "project_sqft_industrial": "Industrial/warehouse square footage.",
    "project_keys_hotel": "Number of hotel keys/rooms.",
    "project_phasing": "Phasing description (e.g., Phase I 2026–2028).",
    "expected_completion_date": "Expected completion date or timeline description.",
    # Financing
    "financing_structure": "Free-text summary of the financing structure.",
    "mentions_pay_go": "True if pay-as-you-go mentioned.",
    "mentions_upfront_bonds": "True if upfront bonds mentioned.",
    "mentions_private_placement_or_direct_purchase": "True if private placement or direct purchase mentioned.",
    "minimum_coverage_ratio": "Minimum debt service coverage ratio, if stated.",
    "reserve_fund_required": "True if a reserve fund is required.",
    "additional_bonds_test_description": "Description of any additional bonds test.",
    # Social impact
    "has_affordable_housing_component": "True if affordable housing is mentioned.",
    "has_local_hiring_or_jobs_targets": "True if local hiring or jobs targets are mentioned.",
    "has_community_facility": "True if school, healthcare, or civic facility is mentioned.",
    "environmental_or_brownfield_remediation": "True if environmental/brownfield remediation is mentioned.",
    "impact_or_policy_keywords": "Raw matched impact/policy phrases.",
    # Scoring
    "size_score": "Score 0–5 based on TIF amount or total development cost.",
    "growth_score": "Score 0–5 based on AV/revenue growth metrics.",
    "complexity_score": "Score 0–5 based on multiple revenue sources, phased projects, etc.",
    "impact_score": "Score 0–5 based on affordable housing, jobs, community facilities.",
    "total_priority_score": "Weighted combination: 0.4*size + 0.3*growth + 0.3*impact ± complexity adj.",
    # Meta
    "scrape_date": "Date the record was scraped.",
    "raw_text_snippet": "Short snippet of raw text for debugging/context.",
}

# Valid status values
VALID_STATUSES = {
    "proposed", "under_study", "pending_approval",
    "active", "amending", "expiring", "unknown",
}


@dataclass
class TIFOpportunity:
    """A single TIF deal/opportunity record."""

    # --- Identification ---
    source_city: Optional[str] = None
    source_state: Optional[str] = None
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    record_source_link: Optional[str] = None

    # --- District-level ---
    district_name: Optional[str] = None
    district_id_or_guid: Optional[str] = None
    program_type: Optional[str] = None
    status: str = "unknown"
    creation_date: Optional[str] = None
    expiration_date: Optional[str] = None
    duration_years: Optional[float] = None
    base_assessed_value: Optional[float] = None
    current_assessed_value: Optional[float] = None
    increment_assessed_value: Optional[float] = None
    assessed_value_growth_rate_3yr: Optional[float] = None
    increment_revenue_history: Optional[str] = None
    increment_revenue_latest_year: Optional[float] = None
    existing_tif_debt_outstanding: Optional[float] = None
    existing_debt_service_coverage: Optional[float] = None
    revenue_sources: Optional[str] = None

    # --- Project-level ---
    project_name: Optional[str] = None
    project_type: Optional[str] = None
    developer_or_sponsor_name: Optional[str] = None
    developer_contact_info: Optional[str] = None
    total_development_cost: Optional[float] = None
    tif_eligible_cost: Optional[float] = None
    requested_public_contribution: Optional[float] = None
    public_contribution_type: Optional[str] = None
    project_sqft_residential: Optional[float] = None
    project_units_residential: Optional[int] = None
    project_sqft_retail: Optional[float] = None
    project_sqft_office: Optional[float] = None
    project_sqft_industrial: Optional[float] = None
    project_keys_hotel: Optional[int] = None
    project_phasing: Optional[str] = None
    expected_completion_date: Optional[str] = None

    # --- Financing ---
    financing_structure: Optional[str] = None
    mentions_pay_go: Optional[bool] = None
    mentions_upfront_bonds: Optional[bool] = None
    mentions_private_placement_or_direct_purchase: Optional[bool] = None
    minimum_coverage_ratio: Optional[float] = None
    reserve_fund_required: Optional[bool] = None
    additional_bonds_test_description: Optional[str] = None

    # --- Social impact ---
    has_affordable_housing_component: Optional[bool] = None
    has_local_hiring_or_jobs_targets: Optional[bool] = None
    has_community_facility: Optional[bool] = None
    environmental_or_brownfield_remediation: Optional[bool] = None
    impact_or_policy_keywords: Optional[str] = None

    # --- Scoring (computed) ---
    size_score: float = 0.0
    growth_score: float = 0.0
    complexity_score: float = 0.0
    impact_score: float = 0.0
    total_priority_score: float = 0.0

    # --- Meta ---
    scrape_date: Optional[str] = None
    raw_text_snippet: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @staticmethod
    def field_names() -> List[str]:
        return [f.name for f in fields(TIFOpportunity)]
