"""
Adapter for TIF policy/program documents that embed deal parameters.

These are typically HTML pages or PDFs published by economic development
agencies that describe TIF policies, scoring criteria, and sometimes list
specific project/district mentions or structured tables.

This adapter:
1. Scrapes an agency's TIF program page for links to policy documents.
2. Fetches and parses HTML content and linked PDFs.
3. Extracts structured tables (if present) and unstructured narrative.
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
    extract_dollar_amounts,
    extract_dates,
    extract_amount_near_keyword,
    detect_impact_features,
    detect_financing_flags,
    extract_matched_keywords,
    classify_project_type,
    normalize_status,
)
from scrapers.base_adapter import BaseSourceAdapter

logger = logging.getLogger(__name__)


class PolicyDocumentAdapter(BaseSourceAdapter):
    """Scraper for TIF policy documents and program pages."""

    def discover_urls(self) -> List[str]:
        """
        Start from the base_url (a TIF program/policy page) and discover
        linked sub-pages and PDFs.
        """
        if not self.base_url:
            return []

        urls: List[str] = [self.base_url]  # Always include the main page

        try:
            resp = requests.get(self.base_url, timeout=30)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            for link in soup.find_all("a", href=True):
                href = link["href"]
                full_url = urljoin(self.base_url, href)
                link_text = link.get_text(strip=True).lower()

                # Include links with TIF keywords or PDF links on the page
                if contains_tif_keyword(link_text) or contains_tif_keyword(href.lower()):
                    urls.append(full_url)
                elif href.lower().endswith(".pdf"):
                    urls.append(full_url)

        except requests.RequestException:
            self.logger.exception("Failed to load policy page: %s", self.base_url)

        return list(dict.fromkeys(urls))  # deduplicate preserving order

    def fetch_raw(self, urls: List[str]) -> List[Dict[str, Any]]:
        """Fetch HTML pages and PDFs."""
        results: List[Dict[str, Any]] = []

        for url in urls:
            try:
                resp = requests.get(url, timeout=60)
                resp.raise_for_status()
                content_type = resp.headers.get("Content-Type", "")

                if "pdf" in content_type or url.lower().endswith(".pdf"):
                    text = self._extract_pdf_text(resp.content)
                    if text:
                        results.append({
                            "url": url,
                            "content_type": "pdf_text",
                            "data": text,
                        })
                else:
                    results.append({
                        "url": url,
                        "content_type": "html",
                        "data": resp.text,
                    })
            except requests.RequestException:
                self.logger.exception("Failed to fetch: %s", url)

        return results

    def parse_to_records(self, raw_data: List[Dict[str, Any]]) -> List[TIFOpportunity]:
        """Parse HTML pages and PDF text into TIFOpportunity records."""
        records: List[TIFOpportunity] = []

        for raw in raw_data:
            url = raw["url"]
            if raw["content_type"] == "html":
                records.extend(self._parse_html(raw["data"], url))
            elif raw["content_type"] == "pdf_text":
                records.extend(self._parse_text(raw["data"], url))

        return records

    def _parse_html(self, html: str, url: str) -> List[TIFOpportunity]:
        """
        Parse an HTML page for TIF project/district information.

        Looks for:
        - Tables with TIF district/project data.
        - Paragraphs with specific project mentions.
        """
        records: List[TIFOpportunity] = []
        soup = BeautifulSoup(html, "html.parser")

        # Extract text for general processing
        page_text = soup.get_text(separator=" ", strip=True)
        if not contains_tif_keyword(page_text):
            return records

        # Try to find tables with district/project data
        for table in soup.find_all("table"):
            table_records = self._parse_html_table(table, url)
            records.extend(table_records)

        # If no table records found, try to extract from narrative text
        if not records:
            opp = self._extract_from_narrative(page_text, url)
            if opp:
                records.append(opp)

        return records

    def _parse_html_table(self, table, url: str) -> List[TIFOpportunity]:
        """Extract records from an HTML table."""
        records: List[TIFOpportunity] = []
        rows = table.find_all("tr")
        if len(rows) < 2:
            return records

        # First row as headers
        headers = [th.get_text(strip=True).lower() for th in rows[0].find_all(["th", "td"])]
        if not headers:
            return records

        # Check if this looks like a TIF-related table
        header_text = " ".join(headers)
        if not contains_tif_keyword(header_text) and \
           not any(h in header_text for h in ["district", "project", "name", "status"]):
            return records

        for row in rows[1:]:
            cells = [td.get_text(strip=True) for td in row.find_all("td")]
            if len(cells) != len(headers):
                continue

            row_dict = dict(zip(headers, cells))
            opp = self._table_row_to_opportunity(row_dict, url)
            if opp:
                records.append(opp)

        return records

    def _table_row_to_opportunity(
        self, row: Dict[str, str], url: str
    ) -> Optional[TIFOpportunity]:
        """Map a table row dict to a TIFOpportunity."""
        # Try to find a name column
        name = None
        for key in ["district name", "project name", "name", "tif district", "district"]:
            if key in row and row[key]:
                name = row[key]
                break
        if not name:
            return None

        def get_float(key: str) -> Optional[float]:
            for k in [key, key.replace("_", " ")]:
                if k in row:
                    try:
                        return float(row[k].replace(",", "").replace("$", ""))
                    except (ValueError, AttributeError):
                        pass
            return None

        status_raw = row.get("status", row.get("district status", ""))

        return TIFOpportunity(
            source_city=self.city,
            source_state=self.state,
            source_name=self.name,
            source_url=self.base_url,
            record_source_link=url,
            district_name=name,
            program_type="TIF",
            status=normalize_status(status_raw),
            base_assessed_value=get_float("base assessed value") or get_float("base eav"),
            current_assessed_value=get_float("current assessed value") or get_float("current eav"),
            total_development_cost=get_float("total cost") or get_float("total development cost"),
            requested_public_contribution=get_float("tif assistance") or get_float("public contribution"),
            scrape_date=date.today().isoformat(),
        )

    def _parse_text(self, text: str, url: str) -> List[TIFOpportunity]:
        """Parse PDF text for TIF information."""
        if not contains_tif_keyword(text):
            return []

        opp = self._extract_from_narrative(text, url)
        return [opp] if opp else []

    def _extract_from_narrative(self, text: str, url: str) -> Optional[TIFOpportunity]:
        """
        Extract a TIFOpportunity from narrative/unstructured text.
        Similar to AgendaPDFAdapter's extraction but focused on policy docs.
        """
        impact = detect_impact_features(text)
        financing = detect_financing_flags(text)
        keywords = extract_matched_keywords(text)

        # Try to find a project/district name
        name = None
        for pattern in [
            r"(?:TIF|Redevelopment)\s+(?:Plan|Project|District)\s+(?:for|:|-)\s*[\"']?([A-Z][A-Za-z0-9\s\-&']+)",
            r"(?:Project|District)\s+Name\s*:\s*([^\n]+)",
        ]:
            m = re.search(pattern, text)
            if m:
                name = m.group(1).strip().rstrip(".")
                break

        total_cost = (
            extract_amount_near_keyword(text, "total project cost")
            or extract_amount_near_keyword(text, "total development cost")
        )
        public_contrib = (
            extract_amount_near_keyword(text, "TIF assistance")
            or extract_amount_near_keyword(text, "public investment")
        )

        snippet = text[:500].replace("\n", " ").strip()

        return TIFOpportunity(
            source_city=self.city,
            source_state=self.state,
            source_name=self.name,
            source_url=self.base_url,
            record_source_link=url,
            district_name=name,
            program_type="TIF",
            status="unknown",
            total_development_cost=total_cost,
            requested_public_contribution=public_contrib,
            financing_structure=None,
            mentions_pay_go=financing["pay_go"],
            mentions_upfront_bonds=financing["upfront_bonds"],
            mentions_private_placement_or_direct_purchase=financing["private_placement"],
            has_affordable_housing_component=impact["affordable_housing"],
            has_local_hiring_or_jobs_targets=impact["local_hiring_jobs"],
            has_community_facility=impact["community_facility"],
            environmental_or_brownfield_remediation=impact["environmental_brownfield"],
            impact_or_policy_keywords="; ".join(keywords) if keywords else None,
            scrape_date=date.today().isoformat(),
            raw_text_snippet=snippet,
        )

    def _extract_pdf_text(self, content: bytes) -> str:
        """Extract text from PDF bytes."""
        try:
            import pdfplumber
        except ImportError:
            logger.error("pdfplumber not installed")
            return ""

        text_parts: List[str] = []
        try:
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
        except Exception:
            logger.exception("Failed to extract PDF text")
        return "\n\n".join(text_parts)
