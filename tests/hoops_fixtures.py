"""Real NBA responses from 2026-12-20, replayed so tests never need the network."""

import json

from hoops_core.provider import DataHub
from hoops_core.suppliers.nba_stats import NBAStatsSupplier
from hoops_core.suppliers.recorded import FOLDER, RecordedSupplier


def load(name: str) -> dict:
    return json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))


def fetch(endpoint, timeout, **params):
    return RecordedSupplier()._replay(endpoint, timeout, **params)


def provider(fetch=None, **kwargs) -> DataHub:
    """Recorded data, or a stand-in for the live NBA.com supplier when ``fetch`` is given."""
    supplier = NBAStatsSupplier(fetch=fetch) if fetch else RecordedSupplier()
    return DataHub(supplier, supplier, pause=0, **kwargs)
