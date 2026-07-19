"""FastAPI app (PRD 11): WebSocket streaming chat, REST fallback, product
search, recommendations, knowledge ingestion, session history, eval report,
health, and metrics endpoints.
"""
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from backend.app.graph_runner import resume_turn, run_turn
from backend.app.graph_stream import stream_turn
from backend.app.rate_limit import RateLimitExceeded, check_rate_limit
from backend.app.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationMessageOut,
    HealthResponse,
    HitlResumeRequest,
    KnowledgeIngestRequest,
    ProductDetail,
    RecommendationItem,
)
from backend.db.models import ConversationMessage, EvalRun, KnowledgeChunkSource, Product, User
from backend.db.session import get_db
from backend.graph.nodes.hitl_interrupt import resume_hitl
from backend.knowledge.ingest import ingest_product_description, ingest_text
from backend.recommendations.engine import recommend_for_user
from backend.sql_agent.agent import run_sql_agent

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Agentic AI Shopping Assistant", version="3.0")


@app.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket) -> None:
    """Primary streaming chat connection. Client sends one JSON message per
    turn: {"session_id", "message", "user_id"?, "user_name"?}. Server sends
    zero or more {"type": "progress", "node": ...} events per turn followed
    by exactly one {"type": "answer", ...} event (see graph_stream.py)."""
    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_text()
            payload = json.loads(raw)
            session_id = payload["session_id"]
            user_id = payload.get("user_id")

            try:
                check_rate_limit(user_id or session_id)
            except RateLimitExceeded as exc:
                await websocket.send_json({"type": "error", "detail": str(exc)})
                continue

            async for event in stream_turn(session_id, payload["message"], user_id, payload.get("user_name")):
                await websocket.send_json(event)
    except WebSocketDisconnect:
        logger.info("WebSocket client disconnected")


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Non-streaming fallback for simple integrations (PRD 11)."""
    try:
        check_rate_limit(str(request.user_id) if request.user_id else request.session_id)
    except RateLimitExceeded as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc

    result = await run_in_threadpool(
        run_turn, request.session_id, request.message, str(request.user_id) if request.user_id else None, request.user_name
    )
    return ChatResponse(**result)


@app.post("/api/chat/resume", response_model=ChatResponse)
async def chat_resume(request: HitlResumeRequest) -> ChatResponse:
    """Applies a shopper's confirm/reject decision on a proposed long-term
    preference (PRD FR-12) and resumes the paused graph run."""
    await run_in_threadpool(resume_hitl, str(request.preference_id), request.approved)
    result = await run_in_threadpool(resume_turn, request.session_id)
    return ChatResponse(**result)


@app.get("/api/products/search")
async def products_search(q: str, user_id: str | None = None) -> dict:
    """Natural-language product search (SQL Agent + retrieval), per PRD 11.
    Runs the SQL Agent directly rather than the full graph -- this endpoint
    is for simple integrations that just want a catalog answer, not a full
    conversational turn."""
    from backend.llm import get_llm

    # get_llm(), not with_fallback() -- see backend/graph/nodes/sql_query.py
    # for why the SQL Agent can't take a RunnableWithFallbacks.
    result = await run_in_threadpool(run_sql_agent, q, user_id, get_llm())
    return {"answer": result["answer"]}


@app.get("/api/products/{product_id}", response_model=ProductDetail)
async def product_detail(product_id: str, db: Session = Depends(get_db)) -> ProductDetail:
    """Full product record for the storefront UI's product-card detail
    modal (frontend/js/chat.js) -- not in the PRD's API table, added
    alongside the product-card feature since a card needs somewhere to
    link to."""
    try:
        product_uuid = UUID(product_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="product_id must be a UUID") from exc

    product = db.get(Product, product_uuid)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    return ProductDetail(
        product_id=str(product.product_id),
        brand=product.brand,
        model_name=product.model_name,
        category=product.category.value,
        price=float(product.price),
        specs=product.specs,
        stock_quantity=product.stock_quantity,
        description=product.description,
        rating=float(product.rating),
    )


@app.get("/api/users")
async def list_demo_users(db: Session = Depends(get_db)) -> list[dict]:
    """Backs the storefront's demo persona picker. Not in the PRD's API
    table -- the PRD never specified how a shopper becomes a specific
    seeded user, and a login flow is out of scope for a demo storefront, so
    the frontend lets a visitor pick a seeded persona from this list instead
    of implementing real auth. See README's "Status" section."""
    users = db.query(User).order_by(User.name).limit(50).all()
    return [{"user_id": str(u.user_id), "name": u.name} for u in users]


@app.get("/api/recommendations/{user_id}", response_model=list[RecommendationItem])
async def recommendations(user_id: str, db: Session = Depends(get_db)) -> list[RecommendationItem]:
    try:
        user_uuid = UUID(user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="user_id must be a UUID") from exc

    user = db.get(User, user_uuid)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    items = await run_in_threadpool(recommend_for_user, db, user.user_id, user.name)
    return [RecommendationItem(**item) for item in items]


@app.post("/api/knowledge/ingest")
async def knowledge_ingest(request: KnowledgeIngestRequest, db: Session = Depends(get_db)) -> dict:
    """Adds a product description or review to the RAG index (PRD 11)."""
    if request.source == "product_description":
        product = db.get(Product, request.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        product.description = request.text
        chunks = ingest_product_description(db, product)
    elif request.source == "review":
        # Indexes the text into the RAG store only -- this endpoint doesn't
        # create an order-domain Review row (no user_id/rating available
        # here), so it can't go through ingest_review's Review-object path.
        product = db.get(Product, request.product_id)
        if product is None:
            raise HTTPException(status_code=404, detail="Product not found")
        chunks = ingest_text(db, request.product_id, KnowledgeChunkSource.review, request.text, source_id=None)
    else:
        raise HTTPException(status_code=400, detail="source must be 'product_description' or 'review'")

    db.commit()
    return {"chunks_ingested": chunks}


@app.get("/api/sessions/{session_id}/history", response_model=list[ConversationMessageOut])
async def session_history(session_id: str, db: Session = Depends(get_db)) -> list[ConversationMessageOut]:
    messages = (
        db.query(ConversationMessage)
        .filter(ConversationMessage.session_id == session_id)
        .order_by(ConversationMessage.created_at)
        .all()
    )
    return [
        ConversationMessageOut(
            role=m.role, content=m.content, intent=m.intent, created_at=m.created_at.isoformat()
        )
        for m in messages
    ]


@app.get("/api/evals/report")
async def evals_report(db: Session = Depends(get_db)) -> dict:
    """Retrieves the latest evaluation run results (PRD 8.9/11)."""
    latest = db.query(EvalRun).order_by(EvalRun.started_at.desc()).first()
    if latest is None:
        return {"status": "no eval runs yet"}
    return {"run_id": str(latest.run_id), "started_at": latest.started_at.isoformat(), "summary": latest.summary}


@app.get("/api/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Liveness/readiness probe for Kubernetes (PRD 11)."""
    return HealthResponse(status="ok")


@app.get("/api/metrics")
async def metrics(db: Session = Depends(get_db)) -> dict:
    """Internal metrics for Grafana -- not public (PRD 11). In EKS this
    endpoint sits behind the app's internal service, not the public ALB/WAF
    path; the `security` Terraform module is what actually enforces that."""
    message_count = db.query(ConversationMessage).count()
    product_count = db.query(Product).count()
    return {
        "conversation_messages_total": message_count,
        "products_total": product_count,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


# Local-dev convenience only: serves frontend/ directly off the API server
# so `uvicorn backend.app.main:app` is enough to try the demo end-to-end.
# In EKS, CloudFront serves the frontend and this mount is unused (PRD 12.1
# `edge` module) -- mounted last so it never shadows an /api or /ws route.
_FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
if _FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=_FRONTEND_DIR, html=True), name="frontend")
