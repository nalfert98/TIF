"""
Excel output module.

Produces tif_opportunities.xlsx with:
  - "Opportunities" sheet: one row per TIFOpportunity, sorted by priority score.
  - "Field_Descriptions" sheet: auto-generated column documentation.

Features:
  - Clickable hyperlinks for record_source_link.
  - Frozen header row.
  - Auto-filter on all columns.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional

import pandas as pd

from models import TIFOpportunity, FIELD_DESCRIPTIONS

logger = logging.getLogger(__name__)


def records_to_dataframe(records: List[TIFOpportunity]) -> pd.DataFrame:
    """Convert a list of TIFOpportunity records to a DataFrame."""
    rows = [r.to_dict() for r in records]
    df = pd.DataFrame(rows, columns=TIFOpportunity.field_names())
    return df


def write_excel(
    records: List[TIFOpportunity],
    output_path: str | Path = "output/tif_opportunities.xlsx",
    min_score: Optional[float] = None,
) -> Path:
    """
    Write TIF opportunity records to an Excel file.

    Args:
        records: List of scored TIFOpportunity records.
        output_path: Path for the output .xlsx file.
        min_score: If set, only include records with total_priority_score >= min_score.

    Returns:
        Path to the written file.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    df = records_to_dataframe(records)

    # Filter by minimum score if requested
    if min_score is not None:
        df = df[df["total_priority_score"] >= min_score]

    # Sort by total_priority_score descending
    df = df.sort_values("total_priority_score", ascending=False).reset_index(drop=True)

    # Build field descriptions DataFrame
    desc_rows = [
        {"Field": fname, "Description": FIELD_DESCRIPTIONS.get(fname, "")}
        for fname in TIFOpportunity.field_names()
    ]
    desc_df = pd.DataFrame(desc_rows)

    # Write to Excel with formatting
    with pd.ExcelWriter(output_path, engine="xlsxwriter") as writer:
        df.to_excel(writer, sheet_name="Opportunities", index=False)
        desc_df.to_excel(writer, sheet_name="Field_Descriptions", index=False)

        workbook = writer.book

        # --- Format the Opportunities sheet ---
        ws = writer.sheets["Opportunities"]

        # Freeze the top header row
        ws.freeze_panes(1, 0)

        # Auto-filter on all columns
        if not df.empty:
            ws.autofilter(0, 0, len(df), len(df.columns) - 1)

        # Make record_source_link a clickable hyperlink
        link_col_idx = TIFOpportunity.field_names().index("record_source_link")
        url_format = workbook.add_format({
            "font_color": "blue",
            "underline": True,
        })
        for row_idx in range(len(df)):
            url = df.iloc[row_idx]["record_source_link"]
            if url and isinstance(url, str) and url.startswith("http"):
                ws.write_url(
                    row_idx + 1,  # +1 for header row
                    link_col_idx,
                    url,
                    url_format,
                    string=url[:50] + "..." if len(url) > 50 else url,
                )

        # Set reasonable column widths
        header_format = workbook.add_format({"bold": True, "bg_color": "#D9E1F2"})
        for col_idx, col_name in enumerate(df.columns):
            max_len = max(
                len(str(col_name)),
                df[col_name].astype(str).str.len().max() if not df.empty else 0,
            )
            # Cap width at 40 characters
            ws.set_column(col_idx, col_idx, min(max_len + 2, 40))
            ws.write(0, col_idx, col_name, header_format)

        # --- Format the Field_Descriptions sheet ---
        ws_desc = writer.sheets["Field_Descriptions"]
        ws_desc.set_column(0, 0, 40)
        ws_desc.set_column(1, 1, 80)
        ws_desc.freeze_panes(1, 0)

    logger.info("Wrote %d records to %s", len(df), output_path)
    return output_path
