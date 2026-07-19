"""Pydantic request/response models for the REST + WebSocket API (PRD 11)."""
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel


class ChatRequest(BaseModel):
    session_id: str
    message: str
    user_id: Optional[UUID] = None
    user_name: Optional[str] = None


class ProductCard(BaseModel):
    """Shared shape for the two sources of structured product data: SQL
    Agent query results (backend/sql_agent/agent.py's _resolve_products,
    which sets category/rating but not score/explanation) and the
    recommendation crew (backend/crews/recommendation_crew.py, which sets
    score/explanation but not category). Optional fields cover whichever
    source didn't populate them."""

    product_id: str
    brand: str
    model_name: str
    price: float
    category: Optional[str] = None
    rating: Optional[float] = None
    score: Optional[float] = None
    explanation: Optional[str] = None


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    intent: Optional[str] = None
    trajectory: list[str] = []
    guardrail_flags: dict[str, Any] = {}
    pending_confirmation: bool = False
    proposed_preference: Optional[dict[str, Any]] = None
    products: list[ProductCard] = []


class HitlResumeRequest(BaseModel):
    session_id: str
    preference_id: UUID
    approved: bool


class ProductSearchResult(BaseModel):
    answer: str
    sql_query: Optional[str] = None


class RecommendationItem(BaseModel):
    product_id: str
    brand: str
    model_name: str
    price: float
    score: float
    signals: list[str]
    explanation: str


class ProductDetail(BaseModel):
    product_id: str
    brand: str
    model_name: str
    category: str
    price: float
    specs: dict[str, Any]
    stock_quantity: int
    description: str
    rating: float


class KnowledgeIngestRequest(BaseModel):
    product_id: UUID
    source: str  # "product_description" | "review"
    text: str


class ConversationMessageOut(BaseModel):
    role: str
    content: str
    intent: Optional[str] = None
    created_at: str


class HealthResponse(BaseModel):
    status: str
