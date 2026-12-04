import re
from typing import Any

_DATE_RE = re.compile(r"\b(\d{1,2}\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|\d{4}-\d{2}-\d{2})\b", re.I)


def cross_check_claims(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Gate 6: Cross-source agreement across independent clusters (not copies).
    Flags conflicts when independent sources report different dates.
    """
    if len(items) <= 1:
        for item in items:
            item.setdefault("agreeing_sources", [])
            item.setdefault("conflict", False)
        return items

    all_domains = [it.get("domain") or "" for it in items if it.get("domain")]
    dates_by_item = [set(_DATE_RE.findall(it.get("text") or it.get("content") or "")) for it in items]
    non_empty_dates = [d for d in dates_by_item if d]
    has_date_conflict = len(non_empty_dates) >= 2 and len({frozenset(d) for d in non_empty_dates}) > 1

    enriched: list[dict[str, Any]] = []
    for idx, it in enumerate(items):
        own_domain = it.get("domain") or ""
        agreeing = [d for j, d in enumerate(all_domains) if j != idx and d and d != own_domain]
        # Deduplicate agreeing domains preserving order
        seen: set[str] = set()
        unique_agreeing = [d for d in agreeing if not (d in seen or seen.add(d))]

        copy_item = dict(it)
        copy_item["agreeing_sources"] = unique_agreeing
        copy_item["conflict"] = has_date_conflict
        if len(unique_agreeing) >= 1 and not has_date_conflict:
            copy_item["cross_bonus"] = 10
        else:
            copy_item["cross_bonus"] = 0
        enriched.append(copy_item)
    return enriched
