"""
Source adapter registry.

Maps source_type strings from config to their adapter classes.
To add a new adapter, import it here and add it to ADAPTER_REGISTRY.
"""

from scrapers.base_adapter import BaseSourceAdapter
from scrapers.open_data_adapter import OpenDataAdapter
from scrapers.agenda_pdf_adapter import AgendaPDFAdapter
from scrapers.policy_document_adapter import PolicyDocumentAdapter

ADAPTER_REGISTRY: dict[str, type[BaseSourceAdapter]] = {
    "open_data_csv": OpenDataAdapter,
    "open_data_json": OpenDataAdapter,
    "agenda_pdf": AgendaPDFAdapter,
    "policy_document": PolicyDocumentAdapter,
}


def get_adapter(source_config: dict) -> BaseSourceAdapter:
    """
    Instantiate the correct adapter for a source config entry.

    Raises ValueError if the source_type is not registered.
    """
    source_type = source_config.get("source_type", "")
    adapter_cls = ADAPTER_REGISTRY.get(source_type)
    if adapter_cls is None:
        raise ValueError(
            f"Unknown source_type '{source_type}'. "
            f"Registered types: {list(ADAPTER_REGISTRY.keys())}"
        )
    return adapter_cls(source_config)
