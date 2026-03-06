"""
Adapter for city/county open data portals that expose TIF district data
as downloadable CSV or JSON datasets.

Examples:
  - St. Louis Open Data: TIF district boundary and financial datasets.
  - Champaign County: TIF district listing via Socrata API.
  - Indianapolis: TIF district data via data.indy.gov.

This adapter supports two source_type values:
  - "open_data_csv": expects a direct CSV download URL.
  - "open_data_json": expects a JSON API endpoint (e.g., Socrata).
"""

from __future__ import annotations

import csv
import io
import logging
from datetime import date
from typing import Any, Dict, List, Optional

import requests

from models import TIFOpportunity
from parser_utils import normalize_status
from scrapers.base_adapter import BaseSourceAdapter

logger = logging.getLogger(__name__)


class OpenDataAdapter(BaseSourceAdapter):
    """Scraper for open data portals that publish TIF data as CSV or JSON."""

    def discover_urls(self) -> List[str]:
        """
        For open data portals the URLs are usually static endpoints
        specified in the config.  Return the base_url directly (or any
        additional endpoint URLs listed in the config).
        """
        urls = [self.base_url] if self.base_url else []
        urls.extend(self.config.get("additional_urls", []))
        return urls

    def fetch_raw(self, urls: List[str]) -> List[Dict[str, Any]]:
        """Download CSV or JSON from each URL."""
        results: List[Dict[str, Any]] = []
        for url in urls:
            try:
                resp = requests.get(url, timeout=30)
                resp.raise_for_status()

                content_type = self.source_type
                if content_type == "open_data_json" or url.endswith(".json"):
                    data = resp.json()
                    results.append({
                        "url": url,
                        "content_type": "json",
                        "data": data,
                    })
                else:
                    # Default to CSV
                    results.append({
                        "url": url,
                        "content_type": "csv",
                        "data": resp.text,
                    })
            except requests.RequestException:
                self.logger.exception("Failed to fetch %s", url)
        return results

    def parse_to_records(self, raw_data: List[Dict[str, Any]]) -> List[TIFOpportunity]:
        """Convert raw CSV/JSON rows into TIFOpportunity records."""
        records: List[TIFOpportunity] = []
        # Configurable field mapping: maps our standard field names to
        # the column names used in this specific source's dataset.
        field_map = self.config.get("field_map", {})

        for raw in raw_data:
            url = raw["url"]
            if raw["content_type"] == "csv":
                rows = self._parse_csv(raw["data"])
            elif raw["content_type"] == "json":
                rows = self._parse_json(raw["data"])
            else:
                self.logger.warning("Unknown content type: %s", raw["content_type"])
                continue

            for row in rows:
                opp = self._row_to_opportunity(row, field_map, url)
                if opp:
                    records.append(opp)

        return records

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _parse_csv(self, text: str) -> List[Dict[str, str]]:
        """Parse CSV text into a list of dicts."""
        reader = csv.DictReader(io.StringIO(text))
        return list(reader)

    def _parse_json(self, data: Any) -> List[Dict[str, Any]]:
        """
        Normalize JSON responses.

        Socrata-style APIs return a top-level list of dicts.
        Some portals wrap results in {"results": [...]}.
        """
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            # Try common wrapper keys
            for key in ("results", "data", "records", "features"):
                if key in data and isinstance(data[key], list):
                    return data[key]
            # If it has "properties" (GeoJSON feature), unwrap
            if "properties" in data:
                return [data["properties"]]
        return []

    def _row_to_opportunity(
        self,
        row: Dict[str, Any],
        field_map: Dict[str, str],
        source_url: str,
    ) -> Optional[TIFOpportunity]:
        """Map a single data row to a TIFOpportunity using the field_map."""
        def get(field: str) -> Optional[str]:
            """Look up a field using the configured mapping, falling back to common names."""
            col = field_map.get(field)
            if col and col in row:
                val = row[col]
                return str(val).strip() if val else None
            # Fallback: try the field name directly and common variants
            for candidate in [field, field.replace("_", " "), field.title()]:
                if candidate in row:
                    val = row[candidate]
                    return str(val).strip() if val else None
            return None

        def get_float(field: str) -> Optional[float]:
            raw = get(field)
            if not raw:
                return None
            try:
                return float(raw.replace(",", "").replace("$", ""))
            except (ValueError, AttributeError):
                return None

        district_name = get("district_name") or get("name") or get("tif_name")
        if not district_name:
            return None

        opp = TIFOpportunity(
            source_city=self.city,
            source_state=self.state,
            source_name=self.name,
            source_url=self.base_url,
            record_source_link=source_url,
            district_name=district_name,
            district_id_or_guid=get("district_id_or_guid") or get("id") or get("objectid"),
            program_type=get("program_type") or "TIF",
            status=normalize_status(get("status")),
            creation_date=get("creation_date") or get("start_date") or get("established"),
            expiration_date=get("expiration_date") or get("end_date") or get("sunset_date"),
            base_assessed_value=get_float("base_assessed_value") or get_float("base_eav"),
            current_assessed_value=get_float("current_assessed_value") or get_float("current_eav"),
            increment_assessed_value=get_float("increment_assessed_value") or get_float("increment_eav"),
            increment_revenue_latest_year=get_float("increment_revenue_latest_year"),
            existing_tif_debt_outstanding=get_float("existing_tif_debt_outstanding"),
            revenue_sources=get("revenue_sources"),
            scrape_date=date.today().isoformat(),
        )

        # Compute duration if we have both dates
        if opp.creation_date and opp.expiration_date:
            try:
                from datetime import datetime
                start = datetime.strptime(opp.creation_date[:10], "%Y-%m-%d")
                end = datetime.strptime(opp.expiration_date[:10], "%Y-%m-%d")
                opp.duration_years = round((end - start).days / 365.25, 1)
            except (ValueError, TypeError):
                pass

        return opp
