"""Unit tests for FAQ engine."""

import pytest

from app.chatbot.faq_engine import FAQEngine, FAQResult


class TestFAQEngine:
    """Tests for FAQEngine class."""

    def test_normalize_question(self):
        """Test question normalization."""
        engine = FAQEngine()

        # Test basic normalization
        assert engine._normalize_question("Hello World?") == "hello world"

        # Test extra whitespace
        assert engine._normalize_question("  Hello   World  ") == "hello world"

        # Test punctuation removal
        assert engine._normalize_question("What\'s new?!") == "whats new"

    def test_faq_result_to_dict(self):
        """Test FAQResult serialization."""
        result = FAQResult(
            found=True,
            question="Test?",
            answer="Answer",
            confidence=0.95,
        )

        data = result.to_dict()
        assert data["found"] is True
        assert data["question"] == "Test?"
        assert data["confidence"] == 0.95

    @pytest.mark.asyncio
    async def test_lookup_without_session(self):
        """Test lookup without database returns not found."""
        engine = FAQEngine()

        result = await engine.lookup("any question")

        assert result.found is False
        assert result.confidence == 0.0
