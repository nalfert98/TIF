#!/usr/bin/env python3
"""
TIF Deal Scraper – CLI entry point.

Usage:
    python main.py run                          # Run all sources once
    python main.py run --cities "St. Louis"     # Filter to specific cities
    python main.py run --min_score 8            # Only output high-priority records
    python main.py schedule --time 06:30        # Run daily at 06:30

See README.md for full documentation.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import List, Optional

import yaml

from models import TIFOpportunity
from scoring import score_opportunity
from scrapers import get_adapter
from excel_output import write_excel
from scheduler import run_on_schedule

logger = logging.getLogger("tif_scraper")

# Project root directory
ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT_DIR / "config" / "sources.yaml"
DEFAULT_OUTPUT = ROOT_DIR / "output" / "tif_opportunities.xlsx"


def load_config(config_path: Path = DEFAULT_CONFIG) -> dict:
    """Load source configuration from YAML."""
    with open(config_path, "r") as f:
        return yaml.safe_load(f)


def setup_logging(level: str = "INFO") -> None:
    """Configure logging for the application."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def run_scraper(
    config_path: Path = DEFAULT_CONFIG,
    cities: Optional[List[str]] = None,
    min_score: Optional[float] = None,
    output_path: Optional[Path] = None,
) -> Path:
    """
    Main scraper pipeline:
    1. Load config and instantiate adapters.
    2. Run each adapter to collect records.
    3. Score all records.
    4. Write to Excel.

    Args:
        config_path: Path to sources.yaml.
        cities: If set, only process sources matching these cities (case-insensitive).
        min_score: If set, only include records with total_priority_score >= min_score.
        output_path: Override the output file path.

    Returns:
        Path to the output Excel file.
    """
    config = load_config(config_path)
    settings = config.get("settings", {})
    sources = config.get("sources", [])

    if output_path is None:
        output_path = ROOT_DIR / settings.get("output_path", "output/tif_opportunities.xlsx")

    # Filter sources by city if requested
    if cities:
        cities_lower = [c.strip().lower() for c in cities]
        sources = [
            s for s in sources
            if s.get("city", "").lower() in cities_lower
        ]
        logger.info("Filtered to %d source(s) for cities: %s", len(sources), cities)

    if not sources:
        logger.warning("No sources to process.")
        return output_path

    # Collect records from all sources
    all_records: List[TIFOpportunity] = []
    failed_sources: List[str] = []

    for source_cfg in sources:
        source_name = source_cfg.get("name", "unknown")
        try:
            adapter = get_adapter(source_cfg)
            records = adapter.run()
            all_records.extend(records)
            logger.info(
                "Source '%s': collected %d record(s)", source_name, len(records)
            )
        except Exception:
            logger.exception("Source '%s' failed entirely", source_name)
            failed_sources.append(source_name)

    # Score all records
    logger.info("Scoring %d total record(s)...", len(all_records))
    for opp in all_records:
        score_opportunity(opp)

    # Write to Excel
    out = write_excel(all_records, output_path, min_score=min_score)

    # Summary
    logger.info("=" * 60)
    logger.info("Scraping complete.")
    logger.info("  Total records:   %d", len(all_records))
    logger.info("  Failed sources:  %s", failed_sources if failed_sources else "none")
    logger.info("  Output file:     %s", out)
    logger.info("=" * 60)

    return out


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        prog="tif_scraper",
        description="TIF Deal Scraper – Aggregate and score TIF opportunities across U.S. cities.",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # --- run command ---
    run_parser = subparsers.add_parser("run", help="Run the scraper once.")
    run_parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Path to sources.yaml config file.",
    )
    run_parser.add_argument(
        "--cities",
        type=str,
        default=None,
        help='Comma-separated list of cities to scrape (e.g., "St. Louis,Champaign").',
    )
    run_parser.add_argument(
        "--min_score",
        type=float,
        default=None,
        help="Minimum total_priority_score to include in output.",
    )
    run_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Override the output Excel file path.",
    )

    # --- schedule command ---
    sched_parser = subparsers.add_parser(
        "schedule", help="Run the scraper daily at a specified time."
    )
    sched_parser.add_argument(
        "--time",
        type=str,
        required=True,
        help='Time to run daily in HH:MM format (24-hour clock), e.g., "06:30".',
    )
    sched_parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help="Path to sources.yaml config file.",
    )
    sched_parser.add_argument(
        "--cities",
        type=str,
        default=None,
        help='Comma-separated list of cities to scrape.',
    )
    sched_parser.add_argument(
        "--min_score",
        type=float,
        default=None,
        help="Minimum total_priority_score to include in output.",
    )

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(1)

    # Load config for log level
    config = load_config(args.config)
    log_level = config.get("settings", {}).get("log_level", "INFO")
    setup_logging(log_level)

    cities = [c.strip() for c in args.cities.split(",")] if args.cities else None

    if args.command == "run":
        run_scraper(
            config_path=args.config,
            cities=cities,
            min_score=args.min_score,
            output_path=args.output,
        )

    elif args.command == "schedule":
        def job():
            run_scraper(
                config_path=args.config,
                cities=cities,
                min_score=args.min_score,
            )

        run_on_schedule(args.time, job)


if __name__ == "__main__":
    main()
