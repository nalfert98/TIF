"""
Base adapter interface for TIF data sources.

Every source adapter must subclass BaseSourceAdapter and implement:
  - discover_urls()  → find relevant URLs/endpoints for the source
  - fetch_raw()      → download raw data (HTML, JSON, CSV, PDF bytes)
  - parse_to_records() → convert raw data into TIFOpportunity records
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Dict, List

from models import TIFOpportunity

logger = logging.getLogger(__name__)


class BaseSourceAdapter(ABC):
    """Abstract base class for all TIF data source adapters."""

    def __init__(self, config: Dict[str, Any]):
        """
        Args:
            config: Source configuration dict from config/sources.yaml.
                    Expected keys: name, city, state, base_url, source_type, etc.
        """
        self.config = config
        self.name = config.get("name", "unknown")
        self.city = config.get("city", "")
        self.state = config.get("state", "")
        self.base_url = config.get("base_url", "")
        self.source_type = config.get("source_type", "")
        self.logger = logging.getLogger(f"adapter.{self.name}")

    @abstractmethod
    def discover_urls(self) -> List[str]:
        """
        Discover relevant URLs or endpoints for this source.

        Returns a list of URLs to fetch (e.g., CSV download links, PDF links,
        or agenda page URLs).
        """
        ...

    @abstractmethod
    def fetch_raw(self, urls: List[str]) -> List[Dict[str, Any]]:
        """
        Fetch raw data from the discovered URLs.

        Args:
            urls: List of URLs from discover_urls().

        Returns:
            A list of raw data dicts, each containing at minimum:
                - "url": the source URL
                - "content_type": "csv", "json", "html", "pdf_text", etc.
                - "data": the raw content (string, bytes, parsed JSON, etc.)
        """
        ...

    @abstractmethod
    def parse_to_records(self, raw_data: List[Dict[str, Any]]) -> List[TIFOpportunity]:
        """
        Parse raw data into standardized TIFOpportunity records.

        Args:
            raw_data: Output from fetch_raw().

        Returns:
            A list of TIFOpportunity records with as many fields populated
            as the source allows.
        """
        ...

    def run(self) -> List[TIFOpportunity]:
        """
        Full pipeline: discover → fetch → parse.

        Wraps each step with error handling so failures in one source don't
        crash the entire scraper.
        """
        try:
            self.logger.info("Discovering URLs for source: %s", self.name)
            urls = self.discover_urls()
            self.logger.info("Found %d URL(s) for %s", len(urls), self.name)

            if not urls:
                self.logger.warning("No URLs discovered for %s", self.name)
                return []

            self.logger.info("Fetching raw data from %s", self.name)
            raw = self.fetch_raw(urls)
            self.logger.info("Fetched %d raw item(s) from %s", len(raw), self.name)

            self.logger.info("Parsing records from %s", self.name)
            records = self.parse_to_records(raw)
            self.logger.info("Parsed %d record(s) from %s", len(records), self.name)

            return records

        except Exception:
            self.logger.exception("Failed to process source: %s", self.name)
            return []
