from typing import Any
from urllib.parse import urlparse

from graph.trust.dedupe import extract_domain
from graph.trust.domain_score import TRUSTED_DOMAINS


def analyze_live_page_links(
    initial_url: str,
    final_url: str,
    outbound_links: list[str] | None = None,
) -> dict[str, Any]:
    """
    Gate 5: Check post-redirect final URL and locate primary source links on the page.
    """
    initial_domain = extract_domain(initial_url)
    final_domain = extract_domain(final_url or initial_url)
    redirected_off_domain = bool(initial_domain and final_domain and initial_domain != final_domain)

    primary_source_url: str | None = None
    for link in outbound_links or []:
        if not link or not link.startswith("http"):
            continue
        dom = extract_domain(link)
        path = urlparse(link).path.lower()
        if any(dom == td or dom.endswith(f".{td}") for td in TRUSTED_DOMAINS) or any(
            seg in path for seg in ("/careers", "/jobs", "/register", "/apply", "/official")
        ):
            primary_source_url = link
            break

    if not primary_source_url and any(
        final_domain == td or final_domain.endswith(f".{td}") for td in TRUSTED_DOMAINS
    ):
        primary_source_url = final_url or initial_url

    bonus = 15 if primary_source_url and not redirected_off_domain else (5 if primary_source_url else 0)
    reasons: list[str] = []
    if primary_source_url:
        reasons.append(f"Primary source link found ({extract_domain(primary_source_url)}) (+{bonus})")
    if redirected_off_domain:
        reasons.append(f"Redirected from {initial_domain} to {final_domain}")

    return {
        "final_url": final_url or initial_url,
        "redirected_off_domain": redirected_off_domain,
        "primary_source_url": primary_source_url,
        "primary_confirmed": bool(primary_source_url and not redirected_off_domain),
        "bonus": bonus,
        "reasons": reasons,
    }
