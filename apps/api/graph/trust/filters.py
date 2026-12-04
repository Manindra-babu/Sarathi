from typing import Any

TOPIC_ALLOWLISTS: dict[str, list[str]] = {
    "hackathons": ["devpost.com", "devfolio.co", "unstop.com", "mlh.io", "ethglobal.com"],
    "jobs": ["linkedin.com", "wellfound.com", "greenhouse.io", "lever.co", "ashbyhq.com"],
    "tech": ["github.com", "pypi.org", "npmjs.com", "docs.python.org", "developer.mozilla.org"],
    "news": ["reuters.com", "apnews.com", "bbc.com", "thehindu.com", "indianexpress.com"],
}

DEFAULT_EXCLUDED_DOMAINS: list[str] = [
    "pinterest.com",
    "quora.com",
    "softonic.com",
    "geeksforgeeks-spam-mirror.example",
]


def infer_topic_and_domains(prompt: str, user_blocklist: list[str] | None = None) -> dict[str, Any]:
    low = (prompt or "").lower()
    topic_key = "general"
    tavily_topic = "general"

    if any(k in low for k in ("hackathon", "hackathons", "bounty", "ideathon", "ctf")):
        topic_key = "hackathons"
    elif any(k in low for k in ("job", "internship", "hiring", "career", "opening", "role")):
        topic_key = "jobs"
    elif any(k in low for k in ("github", "library", "package", "release", "pypi", "npm", "cve")):
        topic_key = "tech"
    elif any(k in low for k in ("news", "announced", "released today", "breaking", "update")):
        topic_key = "news"
        tavily_topic = "news"

    include_domains = list(TOPIC_ALLOWLISTS.get(topic_key, []))
    excluded: list[str] = []
    seen: set[str] = set()
    for d in list(DEFAULT_EXCLUDED_DOMAINS) + list(user_blocklist or []):
        norm = d.strip().lower().lstrip("www.")
        if norm and norm not in seen:
            seen.add(norm)
            excluded.append(norm)
        if len(excluded) >= 150:
            break

    return {
        "topic_key": topic_key,
        "tavily_topic": tavily_topic,
        "include_domains": include_domains,
        "exclude_domains": excluded,
    }
