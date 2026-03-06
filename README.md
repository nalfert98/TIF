# TIF Deal Scraper

A production-quality web scraper that aggregates Tax Increment Financing (TIF) deal opportunities across U.S. cities and counties for municipal/impact finance origination teams.

## Features

- **Pluggable source adapters** – open data portals (CSV/JSON), agenda/minutes PDFs, and policy documents
- **Standardized data model** – 50+ fields covering identification, district financials, project details, financing structure, and social impact
- **Automated scoring** – priority scoring based on deal size, AV growth, complexity, and community impact
- **Excel output** – formatted `.xlsx` with clickable source links, frozen headers, auto-filters, and field documentation
- **Keyword-powered NLP** – regex and proximity-based extraction of dollar amounts, dates, and deal parameters from unstructured text
- **Easy to extend** – add a new city by implementing a single adapter class

## Installation

```bash
# Clone the repository
git clone <repo-url> && cd TIF

# Create a virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate   # Windows

# Install dependencies
pip install -r requirements.txt
```

## Quick Start

```bash
# Run all configured sources
python main.py run

# Run only specific cities
python main.py run --cities "St. Louis,Chicago"

# Only include records scoring >= 8
python main.py run --min_score 8

# Custom output path
python main.py run --output results/my_output.xlsx
```

## Scheduling

### Option A: Built-in scheduler

```bash
# Run daily at 6:30 AM
python main.py schedule --time 06:30
```

### Option B: cron (Linux/Mac)

```bash
# Edit crontab
crontab -e

# Add this line to run daily at 6:30 AM
30 6 * * * cd /path/to/TIF && /path/to/venv/bin/python main.py run >> /var/log/tif_scraper.log 2>&1
```

### Option C: Task Scheduler (Windows)

1. Open Task Scheduler → Create Basic Task
2. Set trigger to "Daily" at your preferred time
3. Action: Start a Program
   - Program: `C:\path\to\venv\Scripts\python.exe`
   - Arguments: `main.py run`
   - Start in: `C:\path\to\TIF`

## Project Structure

```
TIF/
├── main.py                  # CLI entry point
├── models.py                # TIFOpportunity dataclass + field descriptions
├── parser_utils.py          # Text parsing: dollars, dates, keywords, NLP
├── scoring.py               # Priority scoring engine
├── excel_output.py          # Excel file generation with formatting
├── scheduler.py             # Simple daily scheduler
├── requirements.txt
├── config/
│   └── sources.yaml         # Source configuration (cities, URLs, field maps)
├── scrapers/
│   ├── __init__.py           # Adapter registry
│   ├── base_adapter.py       # Abstract base class (discover/fetch/parse)
│   ├── open_data_adapter.py  # CSV/JSON open data portals
│   ├── agenda_pdf_adapter.py # Agenda/minutes PDF scraper
│   └── policy_document_adapter.py  # Policy document scraper
├── output/                   # Generated Excel files (gitignored)
└── tests/
    ├── test_parser_utils.py  # Parser utility tests
    ├── test_scoring.py       # Scoring engine tests
    └── test_models.py        # Data model tests
```

## Adding a New Source Adapter

### 1. Add configuration to `config/sources.yaml`

```yaml
sources:
  - name: "My City TIF Data"
    city: "My City"
    state: "XX"
    source_type: "open_data_json"   # or open_data_csv, agenda_pdf, policy_document
    base_url: "https://data.mycity.gov/resource/xxxx-xxxx.json"
    field_map:
      district_name: "column_name_in_dataset"
      status: "status_column"
```

### 2. Or create a custom adapter class

Create a new file in `scrapers/` that subclasses `BaseSourceAdapter`:

```python
from scrapers.base_adapter import BaseSourceAdapter
from models import TIFOpportunity

class MyCustomAdapter(BaseSourceAdapter):
    def discover_urls(self) -> list[str]:
        # Return URLs to fetch
        ...

    def fetch_raw(self, urls: list[str]) -> list[dict]:
        # Download and return raw data
        ...

    def parse_to_records(self, raw_data: list[dict]) -> list[TIFOpportunity]:
        # Convert raw data to TIFOpportunity records
        ...
```

Then register it in `scrapers/__init__.py`:

```python
from scrapers.my_custom_adapter import MyCustomAdapter

ADAPTER_REGISTRY["my_custom_type"] = MyCustomAdapter
```

## Scoring System

Each record is scored on four dimensions (0–5 each):

| Dimension | Weight | Criteria |
|-----------|--------|----------|
| **Size** | 0.4 | Total development cost or TIF amount ($1M→1, $5M→2, $20M→3, $50M→4, $100M+→5) |
| **Growth** | 0.3 | 3-year compound annual AV growth rate (1%→1, 3%→2, 5%→3, 7%→4, 10%+→5) |
| **Impact** | 0.3 | Affordable housing, jobs, community facilities, brownfield (1.25 each) |
| **Complexity** | 0.1 (bonus) | Multiple revenue sources, phasing, hybrid financing, layered debt |

**Total** = 0.4×size + 0.3×growth + 0.3×impact + 0.1×complexity

## Running Tests

```bash
pytest tests/ -v
```

## Configuration

All sources are configured in `config/sources.yaml`. Global settings include:

- `output_path` – where to write the Excel file
- `output_mode` – `"project"` (one row per project) or `"district"` (one row per district)
- `request_timeout` – HTTP timeout in seconds
- `log_level` – `DEBUG`, `INFO`, `WARNING`, or `ERROR`

## Keywords Searched

The scraper searches for these terms (case-insensitive):

- Tax increment financing, TIF district/plan/project/commission
- Tax allocation district, TIRZ, Urban renewal area
- Community reinvestment area (CRA), Redevelopment area/plan
- TIF bonds/notes, Tax increment bonds
- Project plan, District development program

Documents are flagged as candidates when both a TIF keyword and a finance keyword (bonds, debt service, project cost, etc.) appear within a 300-character window.
