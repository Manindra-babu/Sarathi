from typing import Literal

TrustLabel = Literal["verified", "likely", "unverified", "suspicious"]


def score_to_label(score: int) -> TrustLabel:
    if score >= 80:
        return "verified"
    if score >= 60:
        return "likely"
    if score >= 40:
        return "unverified"
    return "suspicious"


def is_actionable_label(label: str) -> bool:
    """Hard rule 1: no action or alert from unverified/suspicious data."""
    return label in ("verified", "likely")
