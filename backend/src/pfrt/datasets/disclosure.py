"""Strict system replay for disclosures. No implied publication from a period end."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from .standard_model import ObservationRevision, _time, pit_select


@dataclass(frozen=True)
class DisclosureReceipt:
    observation: ObservationRevision
    published_at: str
    vendor_available_at: str
    system_received_at: str
    revision_time: str | None = None  # external correction, distinct from local revised_at

    @property
    def event_time(self) -> str:
        return self.observation.event_time

    def visible_from(self) -> datetime:
        row = self.observation
        public = _time(self.published_at, "PUBLISHED_AT")
        vendor = _time(self.vendor_available_at, "VENDOR_AVAILABLE_AT")
        received = _time(self.system_received_at, "SYSTEM_RECEIVED_AT")
        ingested = _time(row.ingested_at, "INGESTED_AT")
        correction = _time(self.revision_time, "REVISION_TIME", required=row.revision > 1)
        if correction is not None and (row.revision == 1 or correction < public):
            raise ValueError("CORRECTION_ORDER")
        if not (correction or public) <= vendor <= received <= ingested:
            raise ValueError("DISCLOSURE_ORDER")
        return max(ingested, _time(row.available_at, "AVAILABLE_AT"),
                   _time(row.revised_at, "LOCAL_REVISION", required=False) or ingested)


def replay_disclosures(receipts: Iterable[DisclosureReceipt], *, as_of: str) -> list[ObservationRevision]:
    """Without intra-instant sequence evidence, exclude ties with the decision."""
    decision = _time(as_of, "AS_OF")
    # A future ingest must not invalidate an earlier snapshot, even if its
    # disclosure metadata would fail validation once it enters the system.
    visible = []
    for receipt in receipts:
        if _time(receipt.observation.ingested_at, "INGESTED_AT") >= decision:
            continue
        if receipt.visible_from() < decision:
            visible.append(receipt.observation)
    selected = pit_select(visible, as_of=as_of)
    for row in selected:
        if set(row.value) != set(row.units):
            raise ValueError("PIT_INCOMPLETE_UNITS")
    return selected
