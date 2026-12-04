import hashlib
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_STRIP_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid", "ref", "amp"}


def normalize_url(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    if path.endswith("/amp"):
        path = path[:-4] or "/"
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False) if k.lower() not in _STRIP_PARAMS]
    query = urlencode(sorted(query_pairs))
    return urlunparse((scheme, netloc, path, "", query, ""))


def extract_domain(url: str) -> str:
    if not url:
        return ""
    netloc = urlparse(url.strip()).netloc.lower()
    if ":" in netloc:
        netloc = netloc.split(":", 1)[0]
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc


def _tokenize(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]{3,}", (text or "").lower())}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def text_fingerprint(text: str) -> str:
    tokens = sorted(_tokenize(text))[:60]
    return hashlib.sha256(" ".join(tokens).encode("utf-8")).hexdigest()[:16]


def dedupe_candidates(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """
    Gate 2: Collapse URL duplicates and syndicated/rewritten near-duplicates.
    Returns (deduped_candidates, collapsed_count).
    """
    kept: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    kept_tokens: list[tuple[set[str], set[str], int]] = []
    collapsed = 0

    for item in candidates:
        raw_url = item.get("url") or ""
        norm_url = normalize_url(raw_url)
        if norm_url and norm_url in seen_urls:
            collapsed += 1
            continue

        title_toks = _tokenize(item.get("title") or "")
        body_toks = _tokenize(item.get("content") or "")

        matched_idx: int | None = None
        for idx, (kt_title, kt_body, _) in enumerate(kept_tokens):
            if _jaccard(title_toks, kt_title) >= 0.72 or _jaccard(body_toks, kt_body) >= 0.65:
                matched_idx = idx
                break

        if matched_idx is not None:
            collapsed += 1
            domain = extract_domain(raw_url)
            if domain:
                also = kept[matched_idx].setdefault("also_reported_by", [])
                if domain not in also:
                    also.append(domain)
            continue

        if norm_url:
            seen_urls.add(norm_url)
        enriched = dict(item)
        enriched["normalized_url"] = norm_url
        enriched["domain"] = extract_domain(raw_url)
        enriched["fingerprint"] = text_fingerprint(f"{item.get('title', '')} {item.get('content', '')}")
        enriched.setdefault("also_reported_by", [])
        kept_tokens.append((title_toks, body_toks, len(kept)))
        kept.append(enriched)

    return kept, collapsed
