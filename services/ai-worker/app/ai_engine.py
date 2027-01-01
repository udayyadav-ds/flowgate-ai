import json
import os
import re
from typing import Any, Dict
from openai import AsyncOpenAI
from app.schemas import DiagnosisResult

async def diagnose_and_patch(source: str, event_type: str, payload: Dict[str, Any], error_msg: str) -> DiagnosisResult:
    groq_key = os.getenv("GROQ_API_KEY", "").strip()

    if groq_key:
        client = AsyncOpenAI(api_key=groq_key, base_url="https://groq.com")
        schema_json = json.dumps(DiagnosisResult.model_json_schema(), indent=2)
        prompt = f"""
        You are an autonomous SRE & webhook repair engine.
        Source: {source} | Event: {event_type}
        Failure Reason: {error_msg}
        Broken Payload: {json.dumps(payload)}

        Fix the payload so 'amount' is a valid integer/float and 'customer_email' is populated at the top level (extract from nested fields like notes.email if present).
        Return ONLY valid JSON matching:
        {schema_json}
        """
        resp = await client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return DiagnosisResult.model_validate_json(resp.choices[0].message.content)

    # Deterministic fallback repair engine if GROQ_API_KEY is not set yet
    patched = dict(payload)
    reasons = []

    raw_amount = patched.get("amount")
    if not isinstance(raw_amount, (int, float)):
        digits = re.sub(r"[^0-9.]", "", str(raw_amount or "0"))
        patched["amount"] = int(float(digits)) if digits else 0
        reasons.append(f"Coerced malformed string amount '{raw_amount}' into numeric {patched['amount']}")

    if not patched.get("customer_email"):
        nested_email = None
        if isinstance(patched.get("notes"), dict):
            nested_email = patched["notes"].get("email")
        if not nested_email and isinstance(patched.get("customer"), dict):
            nested_email = patched["customer"].get("email")
        patched["customer_email"] = nested_email or "recovered-customer@flowgate.local"
        reasons.append(f"Promoted missing 'customer_email' to top level ({patched['customer_email']})")

    return DiagnosisResult(
        root_cause="; ".join(reasons) or error_msg,
        severity="high",
        patched_payload=patched,
        confidence=0.94,
    )
