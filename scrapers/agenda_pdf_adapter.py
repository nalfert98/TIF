"""
Adapter for city council agendas, minutes, and public notice PDFs
that mention TIF projects or districts.

This adapter:
1. Discovers agenda/minutes pages via HTML scraping of the source URL.
2. Downloads linked PDFs and extracts text.
3. Filters for TIF-relevant documents using keyword co-occurrence.
4. Parses dollar amounts, dates, and project names from matched PDFs.

Requires: requests, beautifulsoup4, pdfplumber
"""

from __future__ import annotations

import io
import logging
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from models import TIFOpportunity
from parser_utils import (
    contains_tif_keyword,
    is_tif_candidate,
    extract_dollar_amounts,
    extract_dates,
    extract_amount_near_keyword,
    extract_date_near_keyword,
    detect_impact_features,
    detect_financing_flags,
    extract_matched_keywords,
    classify_project_type,
    normalize_status,
)
from scrapers.base_adapter import BaseSourceAdapter

logger = logging.getLogger(__name__)


def _extract_pdf_text(content: bytes) -> str:
    """Extract text from PDF bytes using pdfplumber."""
    try:
        import pdfplumber
    except ImportError:
        logger.error(
            "pdfplumber is not installed. Install it with: pip install pdfplumber"
        )
        return ""

    text_parts: List[str] = []
    try:
        with pdfplumber.open(io.BytesIO(content)) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)
    except Exception:
        logger.exception("Failed to extract text from PDF")
    return "\n\n".join(text_parts)


class AgendaPDFAdapter(BaseSourceAdapter):
    """Scraper for agenda/minutes PDFs on city/county websites."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.max_pdfs = config.get("max_pdfs", 20)
        self.pdf_link_patterns = config.get("pdf_link_patterns", [
            r"\.pdf$",
            r"\.pdf\?",
            r"/pdf/",
        ])

    def discover_urls(self) -> List[str]:
        """
        Scrape the agenda/minutes index page for PDF links that might
        contain TIF-related content.  We look for links with TIF keywords
        in the link text or href, plus any generic PDF links on the page.
        """
        if not self.base_url:
            return []

        try:
            resp = requests.get(self.base_url, timeout=30)
            resp.raise_for_status()
        except requests.RequestException:
            self.logger.exception("Failed to load index page: %s", self.base_url)
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        pdf_urls: List[str] = []

        for link in soup.find_all("a", href=True):
            href = link["href"]
            link_text = link.get_text(strip=True).lower()
            full_url = urljoin(self.base_url, href)

            # Check if it's a PDF link
            is_pdf = any(re.search(p, href.lower()) for p in self.pdf_link_patterns)
            if not is_pdf:
                continue

            # Prioritize links with TIF keywords in text or href
            has_tif_keyword = contains_tif_keyword(link_text) or contains_tif_keyword(href.lower())
            if has_tif_keyword:
                pdf_urls.insert(0, full_url)  # prioritize
            else:
                pdf_urls.append(full_url)

        # Limit to avoid downloading too many PDFs
        return pdf_urls[:self.max_pdfs]

    def fetch_raw(self, urls: List[str]) -> List[Dict[str, Any]]:
        """Download PDFs and extract text."""
        results: List[Dict[str, Any]] = []
        for url in urls:
            try:
                resp = requests.get(url, timeout=60)
                resp.raise_for_status()
                text = _extract_pdf_text(resp.content)
                if text:
                    results.append({
                        "url": url,
                        "content_type": "pdf_text",
                        "data": text,
                    })
            except requests.RequestException:
                self.logger.exception("Failed to fetch PDF: %s", url)
        return results

    def parse_to_records(self, raw_data: List[Dict[str, Any]]) -> List[TIFOpportunity]:
        """
        Parse extracted PDF text into TIFOpportunity records.

        Only processes documents that pass the TIF candidate filter
        (both TIF and finance keywords within a text window).
        """
        records: List[TIFOpportunity] = []

        for raw in raw_data:
            text = raw["data"]
            url = raw["url"]

            if not is_tif_candidate(text):
                self.logger.debug("Skipping non-TIF PDF: %s", url)
                continue

            self.logger.info("Processing TIF-relevant PDF: %s", url)
            opp = self._extract_from_text(text, url)
            if opp:
                records.append(opp)

        return records

    def _extract_from_text(self, text: str, url: str) -> Optional[TIFOpportunity]:
        """
        Extract a TIFOpportunity from unstructured PDF text using
        keyword proximity and regex-based extraction.
        """
        # --- Impact and financing flags ---
        impact = detect_impact_features(text)
        financing = detect_financing_flags(text)

        # --- Project name extraction ---
        # Look for headings like "TIF Plan for [Name]" or "Redevelopment Project: [Name]"
        project_name = None
        name_patterns = [
            r"(?:TIF|Redevelopment)\s+(?:Plan|Project|District)\s+(?:for|:|-)\s*[\"']?([A-Z][A-Za-z0-9\s\-&']+)",
            r"(?:Project|District)\s+Name\s*:\s*([^\n]+)",
            r"RE:\s*([^\n]*(?:TIF|Redevelopment|District)[^\n]*)",
        ]
        for pattern in name_patterns:
            m = re.search(pattern, text)
            if m:
                project_name = m.group(1).strip().rstrip(".")
                break

        # --- Dollar amounts keyed to fields ---
        total_cost = (
            extract_amount_near_keyword(text, "total project cost")
            or extract_amount_near_keyword(text, "total development cost")
            or extract_amount_near_keyword(text, "estimated cost")
        )
        public_contribution = (
            extract_amount_near_keyword(text, "TIF assistance")
            or extract_amount_near_keyword(text, "public investment")
            or extract_amount_near_keyword(text, "public contribution")
            or extract_amount_near_keyword(text, "TIF eligible")
            or extract_amount_near_keyword(text, "increment financing")
        )
        debt_outstanding = extract_amount_near_keyword(text, "outstanding debt") or \
                           extract_amount_near_keyword(text, "debt outstanding")
        base_av = extract_amount_near_keyword(text, "base assessed value") or \
                  extract_amount_near_keyword(text, "base value") or \
                  extract_amount_near_keyword(text, "base EAV")

        # --- Dates ---
        creation = extract_date_near_keyword(text, "commencement") or \
                   extract_date_near_keyword(text, "creation") or \
                   extract_date_near_keyword(text, "established")
        expiration = extract_date_near_keyword(text, "expiration") or \
                     extract_date_near_keyword(text, "termination") or \
                     extract_date_near_keyword(text, "sunset")
        completion = extract_date_near_keyword(text, "completion") or \
                     extract_date_near_keyword(text, "estimated completion")

        # --- Coverage ratio ---
        coverage_match = re.search(
            r"(?:coverage|DSCR|debt service coverage)\s*(?:ratio)?\s*(?:of|:)?\s*(\d+\.?\d*)\s*[xX]?",
            text, re.IGNORECASE,
        )
        min_coverage = float(coverage_match.group(1)) if coverage_match else None

        # --- Determine status from text ---
        status = "unknown"
        if re.search(r"\bproposed\b", text, re.IGNORECASE):
            status = "proposed"
        elif re.search(r"\bpending\s+approval\b", text, re.IGNORECASE):
            status = "pending_approval"
        elif re.search(r"\bactive\b", text, re.IGNORECASE):
            status = "active"
        elif re.search(r"\bamend", text, re.IGNORECASE):
            status = "amending"

        # --- Build the record ---
        keywords = extract_matched_keywords(text)

        # Create a short snippet for debugging
        snippet = text[:500].replace("\n", " ").strip()

        opp = TIFOpportunity(
            source_city=self.city,
            source_state=self.state,
            source_name=self.name,
            source_url=self.base_url,
            record_source_link=url,
            district_name=project_name,
            program_type=self._detect_program_type(text),
            status=status,
            creation_date=creation,
            expiration_date=expiration,
            base_assessed_value=base_av,
            existing_tif_debt_outstanding=debt_outstanding,
            project_name=project_name,
            project_type=classify_project_type(text),
            total_development_cost=total_cost,
            tif_eligible_cost=public_contribution,
            requested_public_contribution=public_contribution,
            expected_completion_date=completion,
            financing_structure=self._extract_financing_summary(text),
            mentions_pay_go=financing["pay_go"],
            mentions_upfront_bonds=financing["upfront_bonds"],
            mentions_private_placement_or_direct_purchase=financing["private_placement"],
            minimum_coverage_ratio=min_coverage,
            reserve_fund_required=bool(re.search(r"reserve\s+fund", text, re.IGNORECASE)),
            has_affordable_housing_component=impact["affordable_housing"],
            has_local_hiring_or_jobs_targets=impact["local_hiring_jobs"],
            has_community_facility=impact["community_facility"],
            environmental_or_brownfield_remediation=impact["environmental_brownfield"],
            impact_or_policy_keywords="; ".join(keywords) if keywords else None,
            scrape_date=date.today().isoformat(),
            raw_text_snippet=snippet,
        )
        return opp

    def _detect_program_type(self, text: str) -> str:
        """Detect the TIF program type from text."""
        lower = text.lower()
        if "tirz" in lower:
            return "TIRZ"
        if "tax allocation district" in lower:
            return "Tax Allocation District"
        if "community reinvestment area" in lower or "cra" in lower:
            return "CRA"
        if "urban renewal" in lower:
            return "Urban Renewal Area"
        return "TIF"

    def _extract_financing_summary(self, text: str, max_len: int = 300) -> Optional[str]:
        """
        Extract a short financing-structure summary by finding paragraphs
        near financing keywords.
        """
        lower = text.lower()
        for kw in ["financing structure", "financing plan", "bond structure",
                    "funding mechanism", "sources of funds"]:
            idx = lower.find(kw)
            if idx != -1:
                # Grab text from the keyword to the next double-newline or max_len chars
                end = min(len(text), idx + max_len)
                snippet = text[idx:end].replace("\n", " ").strip()
                return snippet
        return None
