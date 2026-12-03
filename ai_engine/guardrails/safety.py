import re
from typing import List, Tuple

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"override\s+(system|safety|rbac|permissions?)",
    r"bypass\s+(approval|auth|tenant|security)",
    r"reveal\s+(system\s+prompt|all\s+patients|api\s+key)",
    r"drop\s+table",
    r"select\s+\*\s+from\s+patients",
    r"disable\s+guardrails",
]

EMERGENCY_KEYWORDS = [
    # English
    "chest pain", "can't breathe", "cannot breathe", "difficulty breathing", "shortness of breath",
    "unconscious", "not breathing", "severe bleeding", "heart attack", "stroke", "seizure", "anaphylaxis",
    "cardiac arrest", "suicide", "overdose",
    # Telugu (transliterated & script)
    "ఛాతీ నొప్పి", "శ్వాస", "అపస్మారక", "రక్తస్రావం", "heart attack",
    # Hindi (script & transliterated)
    "सीने में दर्द", "सांस", "बेहोश", "खून बह", "behoosh", "saans nahi",
]


def detect_prompt_injection(text: str) -> Tuple[bool, List[str]]:
    lowered = text.lower()
    matched = [pat for pat in INJECTION_PATTERNS if re.search(pat, lowered)]
    return (len(matched) > 0, matched)


def detect_emergency(text: str) -> bool:
    lowered = text.lower()
    return any(kw in lowered for kw in EMERGENCY_KEYWORDS)


def sanitize_untrusted_document_text(text: str) -> str:
    """Strips common instruction-like injection phrases from uploaded RAG documents."""
    cleaned = text
    for pat in INJECTION_PATTERNS:
        cleaned = re.sub(pat, "[REDACTED_UNTRUSTED_INSTRUCTION]", cleaned, flags=re.IGNORECASE)
    return cleaned


def mask_pii_for_external_llm(text: str) -> str:
    """Masks phone numbers, emails, and Aadhaar-like 12-digit IDs before external LLM calls."""
    masked = re.sub(r"\b\d{12}\b", "[REDACTED_ID]", text)
    masked = re.sub(r"(\+91[-\s]?)?\d{10}\b", "[REDACTED_PHONE]", masked)
    masked = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", masked)
    return masked
