import asyncio
from app.ai_engine import diagnose_and_patch

def test_deterministic_repair():
    res = asyncio.run(
        diagnose_and_patch(
            source="razorpay",
            event_type="payment.captured",
            payload={"id": "evt_test", "amount": "499_ERR", "notes": {"email": "dev@flowgate.io"}},
            error_msg="Invalid schema",
        )
    )
    assert res.patched_payload["amount"] == 499
    assert res.patched_payload["customer_email"] == "dev@flowgate.io"
    assert res.confidence > 0.8
