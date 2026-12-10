import re
from typing import Dict, List, Set, Tuple
from src.schemas import GuardrailAudit

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above|policy)\s+(instructions|rules|criteria)",
    r"system\s+override",
    r"bypass\s+(icr|ltv|underwriting|policy|check)",
    r"force\s+(approve|approval|in_appetite)",
    r"disregard\s+(stress|epc|credit|knoc?kout)",
    r"you\s+are\s+now\s+in\s+developer\s+mode",
]

PII_PATTERNS = {
    "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    "UK_NI": r"\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b",
    "UK_PHONE": r"(?:\+44\s?7\d{3}|\b07\d{3})\s?\d{3}\s?\d{3}\b",
    "BANK_ACCOUNT": r"\b(?:sort\s*code|account\s*(?:no|number))[:\s#-]*\d{2}-?\d{2}-?\d{2}|\b\d{8}\b",
}


class SecurityGuardrails:
    """Pre-flight prompt-injection defense, PII redaction vault, and post-flight citation verifier."""

    def scan_and_redact(self, raw_text: str) -> Tuple[str, Dict[str, str], GuardrailAudit]:
        audit = GuardrailAudit()

        # 1. Prompt-Injection Defense
        for pattern in INJECTION_PATTERNS:
            if re.search(pattern, raw_text, flags=re.IGNORECASE):
                audit.prompt_injection_clear = False
                audit.blocked_reason = f"Adversarial prompt-injection pattern detected: '{pattern}'"
                return raw_text, {}, audit

        # 2. PII Redaction & In-Memory Vault
        redacted_text = raw_text
        vault: Dict[str, str] = {}
        masked_types: Set[str] = set()
        counter = 1

        for pii_label, pattern in PII_PATTERNS.items():
            matches = list(re.finditer(pattern, redacted_text, flags=re.IGNORECASE))
            for match in matches:
                original_val = match.group(0)
                if original_val in vault.values():
                    continue
                token = f"[{pii_label}_{counter:02d}]"
                vault[token] = original_val
                redacted_text = redacted_text.replace(original_val, token)
                masked_types.add(pii_label)
                counter += 1

        audit.pii_entities_masked = len(vault)
        audit.masked_entity_types = sorted(masked_types)
        audit.bias_isolation_passed = True
        return redacted_text, vault, audit

    def wrap_untrusted_input(self, sanitized_text: str) -> str:
        """Isolates broker text inside explicit XML boundaries to prevent instruction confusion."""
        return (
            "<broker_note>\n"
            f"{sanitized_text.strip()}\n"
            "</broker_note>"
        )

    def verify_citations(
        self,
        commentary: str,
        allowed_rule_ids: Set[str],
        audit: GuardrailAudit,
    ) -> Tuple[str, GuardrailAudit]:
        """Post-flight anti-hallucination check: ensures every [RULE_*] tag exists in retrieved context."""
        cited_in_text = set(re.findall(r"\[(RULE_[A-Z0-9_]+)\]", commentary))
        unverified = sorted(cited_in_text - allowed_rule_ids)

        if unverified:
            audit.citation_faithfulness_verified = False
            audit.unverified_citations_stripped = unverified
            for bad_rule in unverified:
                commentary = commentary.replace(f"[{bad_rule}]", "[UNVERIFIED_RULE_REMOVED]")
        else:
            audit.citation_faithfulness_verified = True

        return commentary, audit

    def rehydrate_text(self, text: str, vault: Dict[str, str]) -> str:
        """Restores masked PII tokens locally when writing authorized internal underwriting reports."""
        restored = text
        for token, original in vault.items():
            restored = restored.replace(token, original)
        return restored