import re
from typing import Any

_FEE_PATTERN = re.compile(
    r"(registration fee|security deposit|pay\s+(rs\.?|inr|\$|₹)\s*\d+|processing fee|pay to confirm|refundable deposit)",
    re.IGNORECASE,
)
_INFORMAL_CONTACT_PATTERN = re.compile(
    r"(whatsapp\s*(only|us|on)|t\.me/|telegram\s*(only|id)|@gmail\.com|@yahoo\.com)",
    re.IGNORECASE,
)
_URGENCY_PATTERN = re.compile(
    r"(only\s+\d+\s+seats?\s+left|guaranteed\s+(job|placement|internship)|100%\s+placement|hurry\s+limited\s+slots)",
    re.IGNORECASE,
)


def check_content_red_flags(text: str, *, title: str = "") -> dict[str, Any]:
    """
    Gate 4: Detect common scam/fake-listing red flags in page or snippet text.
    Returns penalty (int >= 0) and human-readable flags list.
    """
    combined = f"{title}\n{text}"
    flags: list[str] = []
    penalty = 0

    if _FEE_PATTERN.search(combined):
        penalty += 30
        flags.append("Asks for registration fee or deposit (-30)")

    if _INFORMAL_CONTACT_PATTERN.search(combined):
        penalty += 20
        flags.append("Uses personal WhatsApp/Telegram/free email contact (-20)")

    if _URGENCY_PATTERN.search(combined):
        penalty += 15
        flags.append("Uses urgency or guaranteed-outcome language (-15)")

    if len(combined.strip()) < 40:
        penalty += 10
        flags.append("Very little verifiable detail (-10)")

    return {"penalty": penalty, "flags": flags}
