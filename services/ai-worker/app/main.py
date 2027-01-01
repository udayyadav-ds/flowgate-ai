import os
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv
from app.ai_engine import diagnose_and_patch

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "flowgate_ai")

app = FastAPI(title="FlowGate AI — Triage & Replay Engine", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = AsyncIOMotorClient(MONGO_URI)
db = client[DB_NAME]
events_col = db["webhookevents"]

@app.get("/health")
async def health():
    await db.command("ping")
    return {"status": "ok", "service": "ai-worker", "llmMode": "groq" if os.getenv("GROQ_API_KEY") else "deterministic-fallback"}

@app.get("/metrics")
async def get_metrics():
    pipeline = [{"$group": {"_id": "$status", "count": {"$sum": 1}}}]
    counts = {doc["_id"]: doc["count"] async for doc in events_col.aggregate(pipeline)}
    total = sum(counts.values())
    return {
        "total": total,
        "received": counts.get("received", 0),
        "failed": counts.get("failed", 0),
        "diagnosed": counts.get("diagnosed", 0),
        "replayed": counts.get("replayed", 0),
    }

@app.post("/events/{event_id}/diagnose")
async def diagnose_event(event_id: str):
    doc = await events_col.find_one({"eventId": event_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Event not found")

    result = await diagnose_and_patch(
        source=doc.get("source", "unknown"),
        event_type=doc.get("eventType", "unknown"),
        payload=doc.get("payload", {}),
        error_msg=doc.get("errorMessage", "Schema validation error"),
    )

    await events_col.update_one(
        {"eventId": event_id},
        {
            "$set": {
                "status": "diagnosed",
                "aiDiagnosis": result.root_cause,
                "patchedPayload": result.patched_payload,
                "updatedAt": datetime.now(timezone.utc),
            }
        },
    )
    return {"eventId": event_id, "status": "diagnosed", "diagnosis": result.model_dump()}

@app.post("/events/{event_id}/replay")
async def replay_event(event_id: str):
    doc = await events_col.find_one({"eventId": event_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Event not found")

    payload_to_send = doc.get("patchedPayload") or doc.get("payload", {})
    if not payload_to_send.get("customer_email") or not isinstance(payload_to_send.get("amount"), (int, float)):
        raise HTTPException(status_code=400, detail="Payload still invalid; run /diagnose first")

    await events_col.update_one(
        {"eventId": event_id},
        {
            "$set": {"status": "replayed", "updatedAt": datetime.now(timezone.utc)},
            "$inc": {"retryCount": 1},
        },
    )
    return {"eventId": event_id, "status": "replayed", "replayedPayload": payload_to_send}
