"""
FAQ Engine for predefined question answering.

Architecture Decision:
- Trie-based exact match for O(1) lookup performance
- SQLite fallback for fuzzy matching
- Returns structured response allowing downstream routing
- Case-insensitive matching with normalization
"""

import re
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.models import FAQ
from app.database.repositories import FAQRepository
from app.utils.exceptions import FAQNotFoundError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class FAQResult:
    """Result of an FAQ lookup."""

    found: bool
    question: str | None = None
    answer: str | None = None
    category: str | None = None
    confidence: float = 0.0
    source: str = "faq"

    def to_dict(self) -> dict[str, Any]:
        """Convert result to dictionary."""
        return {
            "found": self.found,
            "question": self.question,
            "answer": self.answer,
            "category": self.category,
            "confidence": self.confidence,
            "source": self.source,
        }


class FAQEngine:
    """
    FAQ lookup engine with exact and fuzzy matching.

    Uses an in-memory index for exact matches and database for fuzzy search.
    """

    def __init__(self, session: AsyncSession | None = None) -> None:
        self._session = session
        self._index: dict[str, FAQResult] = {}
        self._initialized = False

    def _normalize_question(self, question: str) -> str:
        """
        Normalize a question for indexing and lookup.

        Steps:
        1. Lowercase
        2. Remove punctuation
        3. Collapse whitespace
        4. Strip
        """
        normalized = question.lower()
        normalized = re.sub(r"[^\w\s]", "", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    async def _build_index(self) -> None:
        """Build in-memory index from database."""
        if self._session is None:
            return

        repo = FAQRepository(self._session)
        faqs = await repo.list_all(limit=1000)

        for faq in faqs:
            normalized = self._normalize_question(faq.question)
            self._index[normalized] = FAQResult(
                found=True,
                question=faq.question,
                answer=faq.answer,
                category=faq.category,
                confidence=1.0,
            )

        self._initialized = True
        logger.info(f"FAQ index built with {len(self._index)} entries")

    async def lookup(self, question: str) -> FAQResult:
        """
        Look up a question in the FAQ database.

        Flow:
        1. Exact match via in-memory index
        2. Fuzzy match via database search
        3. Return "Not Found" if no match

        Args:
            question: User's question

        Returns:
            FAQResult with answer or not-found status
        """
        if not self._initialized and self._session is not None:
            await self._build_index()

        normalized = self._normalize_question(question)

        # Step 1: Exact match
        if normalized in self._index:
            logger.debug(f"FAQ exact match found for: {question[:50]}...")
            return self._index[normalized]

        # Step 2: Fuzzy match via database
        if self._session is not None:
            try:
                repo = FAQRepository(self._session)
                # Search by keyword extraction
                keywords = [w for w in normalized.split() if len(w) > 3]

                for keyword in keywords:
                    results = await repo.search_by_keyword(keyword)
                    if results:
                        best_match = results[0]
                        logger.debug(f"FAQ fuzzy match found for: {question[:50]}...")
                        return FAQResult(
                            found=True,
                            question=best_match.question,
                            answer=best_match.answer,
                            category=best_match.category,
                            confidence=0.7,
                        )
            except Exception as e:
                logger.warning(f"FAQ fuzzy search failed: {e}")

        # Step 3: Not found
        logger.info(f"FAQ not found for: {question[:50]}...")
        return FAQResult(
            found=False,
            question=question,
            answer=None,
            confidence=0.0,
        )

    async def add_faq(self, question: str, answer: str, category: str | None = None) -> FAQ:
        """
        Add a new FAQ entry.

        Args:
            question: The question
            answer: The answer
            category: Optional category

        Returns:
            Created FAQ entity
        """
        if self._session is None:
            raise FAQNotFoundError("No database session available")

        repo = FAQRepository(self._session)
        faq = FAQ(question=question, answer=answer, category=category)
        created = await repo.create(faq)

        # Update index
        normalized = self._normalize_question(question)
        self._index[normalized] = FAQResult(
            found=True,
            question=question,
            answer=answer,
            category=category,
            confidence=1.0,
        )

        logger.info(f"Added FAQ: {question[:50]}...")
        return created

    async def reload_index(self) -> None:
        """Reload the FAQ index from database."""
        self._index.clear()
        self._initialized = False
        await self._build_index()
