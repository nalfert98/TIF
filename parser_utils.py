"""
Utility functions for parsing unstructured text from PDFs, HTML, and agendas.

All functions are designed to be unit-testable in isolation.
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import List, Tuple, Optional


# ---------------------------------------------------------------------------
# TIF-related keyword lists
# ---------------------------------------------------------------------------

TIF_KEYWORDS: List[str] = [
    "tax increment financing",
    "tif district", "tif plan", "tif project", "tif commission",
    "tax allocation district",
    "tirz",
    "urban renewal area",
    "community reinvestment area", "cra",
    "redevelopment area", "redevelopment plan",
    "tif bonds", "tif notes", "tax increment bonds",
    "project plan", "district development program",
]

FINANCE_KEYWORDS: List[str] = [
    "bonds", "debt service", "incremental tax", "project cost",
    "financing", "bond issue", "tax increment revenue",
    "assessed value", "base value", "increment value",
]

IMPACT_KEYWORDS: dict[str, List[str]] = {
    "affordable_housing": [
        "affordable housing", "low-income housing", "workforce housing",
        "inclusionary", "income-restricted",
    ],
    "local_hiring_jobs": [
        "local hiring", "jobs target", "job creation", "employment goal",
        "workforce development", "hiring requirement",
    ],
    "community_facility": [
        "school", "healthcare", "hospital", "civic center", "community center",
        "library", "fire station", "police station", "public safety",
    ],
    "environmental_brownfield": [
        "brownfield", "environmental remediation", "contamination",
        "soil remediation", "environmental cleanup", "superfund",
    ],
}

PAY_GO_PATTERNS = [
    r"pay[\-\s]*as[\-\s]*you[\-\s]*go",
    r"pay[\-\s]*go",
    r"paygo",
]

UPFRONT_BOND_PATTERNS = [
    r"upfront\s+bond", r"advance\s+bond", r"bond\s+issuance",
    r"bond\s+issue", r"revenue\s+bonds?\b", r"general\s+obligation\s+bonds?\b",
]

PRIVATE_PLACEMENT_PATTERNS = [
    r"private\s+placement", r"direct\s+purchase", r"bank\s+qualified",
    r"privately\s+placed",
]


# ---------------------------------------------------------------------------
# Dollar amount extraction
# ---------------------------------------------------------------------------

# Matches patterns like $1,234,567 or $1.5 million/billion or $1,234,567.89
_DOLLAR_RE = re.compile(
    r"\$\s*([\d,]+(?:\.\d+)?)\s*(million|billion|mil|bil|m|b)?",
    re.IGNORECASE,
)


def extract_dollar_amounts(text: str) -> List[Tuple[float, str]]:
    """
    Extract dollar amounts from text.

    Returns a list of (value_in_dollars, context_snippet) tuples.
    The context snippet includes ±60 characters around the match for linking
    the amount to the correct field later.
    """
    results: List[Tuple[float, str]] = []
    for m in _DOLLAR_RE.finditer(text):
        raw_number = m.group(1).replace(",", "")
        try:
            value = float(raw_number)
        except ValueError:
            continue

        multiplier_str = (m.group(2) or "").lower()
        if multiplier_str in ("million", "mil", "m"):
            value *= 1_000_000
        elif multiplier_str in ("billion", "bil", "b"):
            value *= 1_000_000_000

        # Capture surrounding context
        start = max(0, m.start() - 60)
        end = min(len(text), m.end() + 60)
        context = text[start:end].replace("\n", " ").strip()
        results.append((value, context))

    return results


# ---------------------------------------------------------------------------
# Date extraction
# ---------------------------------------------------------------------------

_DATE_PATTERNS = [
    # "January 15, 2024" or "Jan 15, 2024"
    (re.compile(
        r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
        r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
        r"Dec(?:ember)?)\s+\d{1,2},?\s+\d{4})",
        re.IGNORECASE,
    ), ["%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y"]),
    # "12/31/2024" or "12-31-2024"
    (re.compile(r"(\d{1,2}[/\-]\d{1,2}[/\-]\d{4})"), ["%m/%d/%Y", "%m-%d-%Y"]),
    # "2024-12-31" (ISO)
    (re.compile(r"(\d{4}-\d{2}-\d{2})"), ["%Y-%m-%d"]),
]


def extract_dates(text: str) -> List[Tuple[str, str]]:
    """
    Extract dates from text.

    Returns a list of (iso_date_string, context_snippet) tuples.
    """
    results: List[Tuple[str, str]] = []
    for pattern, formats in _DATE_PATTERNS:
        for m in pattern.finditer(text):
            raw = m.group(1).strip()
            for fmt in formats:
                try:
                    dt = datetime.strptime(raw, fmt)
                    iso = dt.strftime("%Y-%m-%d")
                    start = max(0, m.start() - 60)
                    end = min(len(text), m.end() + 60)
                    context = text[start:end].replace("\n", " ").strip()
                    results.append((iso, context))
                    break
                except ValueError:
                    continue
    return results


# ---------------------------------------------------------------------------
# Keyword detection helpers
# ---------------------------------------------------------------------------

def contains_tif_keyword(text: str) -> bool:
    """Return True if any TIF-related keyword appears in the text."""
    lower = text.lower()
    return any(kw in lower for kw in TIF_KEYWORDS)


def contains_finance_keyword(text: str) -> bool:
    """Return True if any finance-related keyword appears in the text."""
    lower = text.lower()
    return any(kw in lower for kw in FINANCE_KEYWORDS)


def is_tif_candidate(text: str, window_size: int = 300) -> bool:
    """
    Determine if a document is a TIF candidate by checking whether both a
    TIF keyword and a finance keyword appear within a sliding text window
    of `window_size` characters.
    """
    lower = text.lower()
    for i in range(0, len(lower) - window_size + 1, 100):
        window = lower[i:i + window_size]
        if any(kw in window for kw in TIF_KEYWORDS) and \
           any(kw in window for kw in FINANCE_KEYWORDS):
            return True
    # Also check the tail of the text
    tail = lower[-(window_size):]
    if any(kw in tail for kw in TIF_KEYWORDS) and \
       any(kw in tail for kw in FINANCE_KEYWORDS):
        return True
    return False


def detect_impact_features(text: str) -> dict[str, bool]:
    """
    Scan text for social impact keywords and return a dict of boolean flags.

    Keys: affordable_housing, local_hiring_jobs, community_facility,
          environmental_brownfield.
    """
    lower = text.lower()
    return {
        category: any(kw in lower for kw in keywords)
        for category, keywords in IMPACT_KEYWORDS.items()
    }


def detect_financing_flags(text: str) -> dict[str, bool]:
    """
    Scan text for financing-structure keywords and return boolean flags.

    Keys: pay_go, upfront_bonds, private_placement.
    """
    lower = text.lower()
    return {
        "pay_go": any(re.search(p, lower) for p in PAY_GO_PATTERNS),
        "upfront_bonds": any(re.search(p, lower) for p in UPFRONT_BOND_PATTERNS),
        "private_placement": any(
            re.search(p, lower) for p in PRIVATE_PLACEMENT_PATTERNS
        ),
    }


def extract_matched_keywords(text: str) -> List[str]:
    """Return all TIF + impact keywords found in the text (deduplicated)."""
    lower = text.lower()
    found: List[str] = []
    for kw in TIF_KEYWORDS:
        if kw in lower:
            found.append(kw)
    for category, keywords in IMPACT_KEYWORDS.items():
        for kw in keywords:
            if kw in lower:
                found.append(kw)
    return list(dict.fromkeys(found))  # deduplicate, preserve order


# ---------------------------------------------------------------------------
# Proximity-based field extraction
# ---------------------------------------------------------------------------

def extract_amount_near_keyword(
    text: str,
    keyword: str,
    max_distance: int = 150,
) -> Optional[float]:
    """
    Find a dollar amount that appears within `max_distance` characters of
    a given keyword.  Returns the dollar amount closest to the keyword,
    or None if nothing is found.
    """
    lower = text.lower()
    kw_lower = keyword.lower()
    idx = lower.find(kw_lower)
    if idx == -1:
        return None

    # Extract from a window around the keyword
    start = max(0, idx - max_distance)
    end = min(len(text), idx + len(keyword) + max_distance)
    window_text = text[start:end]
    amounts = extract_dollar_amounts(window_text)
    if not amounts:
        return None

    # Return the amount whose match is closest to the keyword within the window
    kw_pos_in_window = idx - start
    best: Optional[Tuple[float, float]] = None
    for value, ctx in amounts:
        # Rough position of the amount in the window
        amt_pos = window_text.find(ctx[:20]) if ctx else kw_pos_in_window
        dist = abs(amt_pos - kw_pos_in_window)
        if best is None or dist < best[1]:
            best = (value, dist)
    return best[0] if best else None


def extract_date_near_keyword(
    text: str,
    keyword: str,
    max_distance: int = 150,
) -> Optional[str]:
    """
    Find a date that appears within `max_distance` characters of a keyword.
    Returns ISO date string or None.
    """
    lower = text.lower()
    kw_lower = keyword.lower()
    idx = lower.find(kw_lower)
    if idx == -1:
        return None

    start = max(0, idx - max_distance)
    end = min(len(text), idx + len(keyword) + max_distance)
    window_text = text[start:end]
    dates = extract_dates(window_text)
    return dates[0][0] if dates else None


# ---------------------------------------------------------------------------
# Status normalization
# ---------------------------------------------------------------------------

_STATUS_MAP = {
    "active": "active",
    "proposed": "proposed",
    "pending": "pending_approval",
    "pending approval": "pending_approval",
    "under study": "under_study",
    "under review": "under_study",
    "amending": "amending",
    "amendment": "amending",
    "expiring": "expiring",
    "expired": "expiring",
    "completed": "expiring",
    "terminated": "expiring",
}


def normalize_status(raw: Optional[str]) -> str:
    """Normalize a raw status string to one of the canonical status values."""
    if not raw:
        return "unknown"
    lower = raw.strip().lower()
    return _STATUS_MAP.get(lower, "unknown")


# ---------------------------------------------------------------------------
# Project-type classification
# ---------------------------------------------------------------------------

_PROJECT_TYPE_KEYWORDS = {
    "mixed_use": ["mixed use", "mixed-use"],
    "infrastructure": ["infrastructure", "road", "highway", "bridge", "sewer", "water main", "utility"],
    "industrial": ["industrial", "warehouse", "manufacturing", "distribution"],
    "hospitality": ["hotel", "hospitality", "resort", "convention"],
    "education": ["school", "university", "education", "campus"],
    "healthcare": ["hospital", "healthcare", "medical", "clinic"],
    "housing": ["residential", "housing", "apartment", "condo"],
    "general_govt": ["government", "civic", "municipal", "city hall"],
}


def classify_project_type(text: str) -> Optional[str]:
    """Classify a project type from descriptive text using keyword matching."""
    lower = text.lower()
    for ptype, keywords in _PROJECT_TYPE_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return ptype
    return None
