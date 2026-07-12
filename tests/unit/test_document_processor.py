"""Unit tests for document processing pipeline."""

import pytest

from app.parser.processor import DocumentProcessor, TextChunker, TextNormalizer, TextCleaner


class TestTextNormalizer:
    """Tests for TextNormalizer."""

    def test_normalize_line_endings(self):
        """Test line ending normalization."""
        normalizer = TextNormalizer()

        text = "line1\r\nline2\rline3\n"
        result = normalizer.normalize(text)

        assert "\r" not in result
        assert result.count("\n") == 3

    def test_collapse_blank_lines(self):
        """Test collapsing multiple blank lines."""
        normalizer = TextNormalizer()

        text = "para1\n\n\n\n\npara2"
        result = normalizer.normalize(text)

        assert "\n\n\n" not in result
        assert "para1" in result
        assert "para2" in result


class TestTextCleaner:
    """Tests for TextCleaner."""

    def test_remove_control_chars(self):
        """Test control character removal."""
        cleaner = TextCleaner()

        text = "Hello\x00World\x01"
        result = cleaner.clean(text)

        assert "\x00" not in result
        assert "Hello" in result
        assert "World" in result

    def test_normalize_spaces(self):
        """Test multiple space normalization."""
        cleaner = TextCleaner()

        text = "Hello    World"
        result = cleaner.clean(text)

        assert "  " not in result


class TestTextChunker:
    """Tests for TextChunker."""

    def test_small_text_no_split(self):
        """Test that small text isn\'t split."""
        chunker = TextChunker(chunk_size=100)

        text = "Short text"
        chunks = chunker.chunk(text)

        assert len(chunks) == 1
        assert chunks[0] == "Short text"

    def test_chunk_size_respected(self):
        """Test that chunks respect size limit."""
        chunker = TextChunker(chunk_size=50, chunk_overlap=10)

        text = "word " * 100
        chunks = chunker.chunk(text)

        for chunk in chunks:
            assert len(chunk) <= 60  # chunk_size + some flexibility

    def test_empty_text(self):
        """Test empty text handling."""
        chunker = TextChunker()

        chunks = chunker.chunk("")

        assert chunks == []


class TestDocumentProcessor:
    """Tests for DocumentProcessor."""

    def test_process_text(self):
        """Test processing raw text."""
        from datetime import datetime, timezone

        processor = DocumentProcessor(chunk_size=50)

        text = "This is a test document. " * 10
        chunks = processor.process_text(
            text=text,
            file_id="test-123",
            filename="test.txt",
            source="test",
            modified_date=datetime.now(timezone.utc),
            file_type="txt",
        )

        assert len(chunks) > 0
        from app.parser.processor import TextChunk
        assert all(isinstance(c, TextChunk) for c in chunks)
        assert all(c.metadata.file_id == "test-123" for c in chunks)
        assert all(c.metadata.chunk_id >= 0 for c in chunks)
