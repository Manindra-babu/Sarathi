from typing import Any

from graph.trust.filters import TOPIC_ALLOWLISTS

TRUSTED_DOMAINS: set[str] = {d for domains in TOPIC_ALLOWLISTS.values() for d in domains} | {
    "wikipedia.org",
    "who.int",
    "gov.in",
    "edu",
}

KNOWN_BRAND_DOMAINS: list[str] = [
    "devfolio.co",
    "devpost.com",
    "unstop.com",
    "mlh.io",
    "github.com",
    "linkedin.com",
    "wellfound.com",
    "google.com",
]

FREE_HOSTING_INDICATORS: tuple[str, ...] = (
    "blogspot.com",
    "wixsite.com",
    "weebly.com",
    "wordpress.com",
    "000webhostapp.com",
    "netlify.app",
    "vercel.app",
)

SUSPICIOUS_TLDS: tuple[str, ...] = (".xyz", ".tk", ".ml", ".ga", ".cf", ".gq", ".top")


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def _is_lookalike(domain: str) -> str | None:
    if not domain or domain in KNOWN_BRAND_DOMAINS:
        return None
    for brand in KNOWN_BRAND_DOMAINS:
        if domain.endswith(f".{brand}"):
            return None
        dist = _levenshtein(domain, brand)
        if 1 <= dist <= 2:
            return brand
    return None


def score_domain(
    url: str,
    domain: str,
    *,
    user_vote: int = 0,
    domain_age_days: int | None = None,
    pass_type: str = "allowlist",
) -> dict[str, Any]:
    """
    Gate 3: Score domain trust from 0 to 100 based on allow-list, HTTPS, lookalike,
    free-hosting, domain age, and learned user reputation.
    """
    score = 50 if pass_type == "allowlist" else 35
    reasons: list[str] = []
    rejected = False

    if not domain:
        return {"score": 10, "reasons": ["Missing domain"], "rejected": True}

    if user_vote <= -1:
        return {"score": 0, "reasons": ["Flagged as fake/blocked by you"], "rejected": True}

    if any(domain == d or domain.endswith(f".{d}") for d in TRUSTED_DOMAINS):
        score += 40
        reasons.append("Curated allow-list domain (+40)")

    if url.lower().startswith("https://"):
        score += 5
        reasons.append("HTTPS enabled (+5)")

    if user_vote >= 1:
        score += 20
        reasons.append("Previously trusted by you (+20)")

    if domain_age_days is not None:
        if domain_age_days >= 365:
            score += 15
            reasons.append(f"Established domain ({domain_age_days}d) (+15)")
        elif domain_age_days >= 90:
            score += 8
            reasons.append(f"Moderate domain age ({domain_age_days}d) (+8)")
        elif domain_age_days < 30:
            score -= 15
            reasons.append(f"Very new domain ({domain_age_days}d) (-15)")

    lookalike_of = _is_lookalike(domain)
    if lookalike_of:
        score -= 40
        rejected = True
        reasons.append(f"Lookalike of {lookalike_of} (-40)")

    if any(domain.endswith(fh) for fh in FREE_HOSTING_INDICATORS) or any(
        domain.endswith(tld) for tld in SUSPICIOUS_TLDS
    ):
        score -= 20
        reasons.append("Free-hosting or throwaway domain (-20)")

    clamped = max(0, min(100, score))
    if clamped < 40:
        rejected = True
    return {"score": clamped, "reasons": reasons, "rejected": rejected}
