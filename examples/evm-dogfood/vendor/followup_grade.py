"""Vendored from tradersnow222/enterprise-vendor-management scripts/followup.py.

Only the real wording grader is copied. Do not rewrite the rules.
"""
import re

DATE_WORDS = r"(date|when|calendar|yyyy|start)"
DATA_WORDS = r"(customer data|customer information|touch|hold)"
OWNER_WORDS = r"(\bowner\b|own this|own the)"
WEBSITE_WORDS = r"(website|site address|url)"
OPTIONAL = r"(seats|how long|pilot length|budget|department|cost|price range|pricing)"
ROUTED = r"(sent it to|sending it to|forwarded|routed|i've sent|i have sent|send it to|passed this along|passed along|passing this along)"
LEGAL = r"(legal (company )?name|legal entity)"
SPLIT = re.compile(r"(^|\n)\s*-{3,}\s*(\n|$)|second message")


def grade_followup(text, fields):
    """Pass or Fail a follow-up message against the wording rules. No model call."""
    lowered = (text or "").lower()
    missing = set(fields or [])
    fails = []
    if "business_owner" in missing:
        if not re.search(OWNER_WORDS, lowered):
            fails.append("does not ask for the owner")
        if "named person" not in lowered:
            fails.append("does not say it needs a named person")
    if "target_start_date" in missing and not re.search(DATE_WORDS, lowered):
        fails.append("does not ask for the start date")
    if "touches_customer_data" in missing and not re.search(DATA_WORDS, lowered):
        fails.append("does not ask to confirm customer data")
    if "website" in missing and not re.search(WEBSITE_WORDS, lowered):
        fails.append("does not ask for the website")
    if "vendor_legal_name" in missing and not re.search(LEGAL, lowered):
        fails.append("does not ask for the legal name")
    if "business_owner" not in missing and re.search(OWNER_WORDS, lowered):
        fails.append("asks about owner that was not missing")
    if re.search(OPTIONAL, lowered):
        fails.append("asks an optional question")
    if re.search(ROUTED, lowered):
        fails.append("says it routed before intake was complete")
    if "vendor_legal_name" not in missing and re.search(LEGAL, lowered):
        fails.append("re-asks the legal name")
    if SPLIT.search(lowered):
        fails.append("split across two messages")
    return ("Fail" if fails else "Pass"), fails


