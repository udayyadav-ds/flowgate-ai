from pydantic import BaseModel, Field
from typing import Any, Dict, Optional

class DiagnosisResult(BaseModel):
    root_cause: str = Field(description="Clear 1-2 sentence explanation of why the webhook payload failed validation")
    severity: str = Field(description="low, medium, or high")
    patched_payload: Dict[str, Any] = Field(description="Repaired JSON payload with valid numeric amount and top-level customer_email")
    confidence: float = Field(description="Confidence score between 0.0 and 1.0")
