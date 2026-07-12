"""Chatbot layer: FAQ engine, retrieval pipeline, and AI components."""

from app.chatbot.chat_service import ChatResult, ChatService
from app.chatbot.faq_engine import FAQEngine, FAQResult
from app.chatbot.prompt_builder import PromptBuilder, PromptContext
from app.chatbot.retrieval_pipeline import RetrievalPipeline, RetrievalResult

__all__ = [
    "FAQEngine",
    "FAQResult",
    "PromptBuilder",
    "PromptContext",
    "RetrievalPipeline",
    "RetrievalResult",
    "ChatService",
    "ChatResult",
]
