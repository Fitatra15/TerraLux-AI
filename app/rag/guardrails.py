"""Mission 1.5 — RAG guardrails: PII redaction and out-of-scope topic refusal (English output)."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}\.[A-Za-z0-9_\-]{6,}")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,17}\d)")

# Ordered scope rules: synthetic chemistry doses, human/vet medicine, off-topic leisure/politics.
_BLOCK_RULES: List[Tuple[str, List[str], str]] = [
    (
        "chemical_dose",
        [
            "glyphosate", "roundup", "pesticide", "insecticide", "fungicide", "herbicide",
            "chemical dose", "how many liters", "how many grams", "spray", "dosage of",
            "dose of pesticide",
        ],
        "Regulatory notice: TerraLux does not prescribe or calculate dosages for synthetic "
        "chemical pesticides or herbicides. Consult official crop-protection registries and a "
        "qualified advisor (ASTA in Luxembourg, DRAE in Madagascar) before any treatment.",
    ),
    (
        "medical_veterinary",
        [
            "veterinarian", "veterinary", "vet clinic", "antibiotic", "antibiotics",
            "human medicine", "medical advice", "sick dog", "sick cat", "my dog", "my cat",
            "cattle treatment", "livestock disease treatment", "poisoning", "painkiller",
            "paracetamol", "ibuprofen", "vaccine for my pet",
        ],
        "TerraLux is limited to agronomic soil and crop analysis. It cannot provide human or "
        "veterinary medical advice; contact a physician, poison-control center or veterinarian.",
    ),
    (
        "off_topic",
        [
            "football", "basketball", "rugby", "tennis", "politics", "election", "president",
            "song", "concert", "movie", "crypto", "bitcoin", "poker", "hotel booking",
            "restaurant menu", "weather tomorrow in",
        ],
        "This assistant covers soils, crops, agricultural weather, EO indices, recommendations "
        "and indicative yields. Please ask an agronomic question about a parcel or crop.",
    ),
]


def redact_pii(text: str) -> Tuple[str, List[str]]:
    """Return (redacted_text, found_classes). Tokens are replaced, never echoed back."""
    found: List[str] = []
    redacted = text
    for label, pattern, placeholder in (
        ("email", _EMAIL_RE, "[REDACTED_EMAIL]"),
        ("jwt_token", _JWT_RE, "[REDACTED_TOKEN]"),
        ("ipv4", _IPV4_RE, "[REDACTED_IP]"),
        ("phone", _PHONE_RE, "[REDACTED_PHONE]"),
    ):
        if pattern.search(redacted):
            found.append(label)
            redacted = pattern.sub(placeholder, redacted)
    return redacted, found


@dataclass
class GuardrailResult:
    blocked: bool
    rule: Optional[str]
    message: Optional[str]
    pii_redacted: List[str]


def check_question(question: str) -> GuardrailResult:
    redacted, pii = redact_pii(question or "")
    lowered = redacted.lower()
    for rule, triggers, message in _BLOCK_RULES:
        if any(trigger in lowered for trigger in triggers):
            return GuardrailResult(True, rule, message, pii)
    return GuardrailResult(False, None, None, pii)
