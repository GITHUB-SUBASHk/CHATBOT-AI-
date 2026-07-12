"""
Chat endpoints with full retrieval pipeline.

Flow: FAQ → Keyword Search → Semantic Search → Prompt Builder → LLM → Final Answer
"""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import ChatServiceDep
from app.api.schemas import ChatRequest, ChatResponse
from app.utils.logging_config import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    chat_service: ChatServiceDep,
) -> ChatResponse:
    """
    Process a user question through the full pipeline:

    FAQ Lookup → Keyword Search → Semantic Search → Prompt Builder → LLM → Final Answer

    Args:
        request: Chat request with user query
        chat_service: Injected chat service with all dependencies

    Returns:
        ChatResponse with answer, source, and confidence
    """
    session_id = request.session_id or str(uuid.uuid4())

    try:
        result = await chat_service.chat(
            query=request.query,
            session_id=session_id,
            search_strategy="hybrid",
        )

        return ChatResponse(
            query=result.query,
            answer=result.answer,
            source=result.source,
            confidence=result.confidence,
            session_id=result.session_id,
            timestamp=datetime.now(timezone.utc),
        )

    except Exception as e:
        logger.error(f"Chat processing failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process query: {str(e)}",
        )
