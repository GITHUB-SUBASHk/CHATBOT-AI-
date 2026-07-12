"""
Document processing pipeline.

Architecture Decision:
- Pipeline pattern: Read → Extract → Normalize → Clean → Chunk → Metadata
- Each step is a pure function for testability
- Metadata propagates through the pipeline
- Chunking strategy: semantic paragraphs with overlap
"""

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.parser.readers import reader_registry
from app.utils.logging_config import get_logger

logger = get_logger(__name__)

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_CHUNK_OVERLAP = 200


@dataclass
class DocumentMetadata:
    """Metadata for a processed document chunk."""

    file_id: str
    filename: str
    source: str
    modified_date: datetime
    chunk_id: int
    file_type: str
    total_chunks: int = 0
    char_count: int = 0
    word_count: int = 0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert metadata to dictionary for storage."""
        return {
            "file_id": self.file_id,
            "filename": self.filename,
            "source": self.source,
            "modified_date": self.modified_date.isoformat(),
            "chunk_id": self.chunk_id,
            "file_type": self.file_type,
            "total_chunks": self.total_chunks,
            "char_count": self.char_count,
            "word_count": self.word_count,
            **self.extra,
        }


@dataclass
class TextChunk:
    """Represents a chunk of processed text."""

    content: str
    metadata: DocumentMetadata


class TextNormalizer:
    """Normalizes extracted text."""

    @staticmethod
    def normalize(text: str) -> str:
        """
        Normalize text by standardizing whitespace and line endings.

        Args:
            text: Raw extracted text

        Returns:
            Normalized text
        """
        # Normalize line endings
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        # Collapse multiple blank lines to single blank line
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Remove leading/trailing whitespace per line
        lines = [line.strip() for line in text.split("\n")]
        text = "\n".join(lines)

        return text.strip()


class TextCleaner:
    """Cleans normalized text."""

    @staticmethod
    def clean(text: str) -> str:
        """
        Clean text by removing artifacts and normalizing punctuation.

        Args:
            text: Normalized text

        Returns:
            Cleaned text
        """
        # Remove control characters except newlines and tabs
        text = "".join(char for char in text if char == "\n" or char == "\t" or char >= " ")

        # Normalize multiple spaces
        text = re.sub(r" +", " ", text)

        # Remove URLs (optional, can be configured)
        # text = re.sub(r"https?://\S+", "", text)

        # Remove excessive punctuation
        text = re.sub(r"[!?]{2,}", "!", text)

        return text.strip()


class TextChunker:
    """Splits text into semantic chunks with overlap."""

    def __init__(
        self,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    ) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def chunk(self, text: str) -> list[str]:
        """
        Split text into overlapping chunks.

        Strategy:
        1. Try to split on paragraph boundaries first
        2. Fall back to sentence boundaries
        3. Final fallback to character count with word boundary

        Args:
            text: Cleaned text

        Returns:
            List of text chunks
        """
        if len(text) <= self.chunk_size:
            return [text] if text else []

        chunks = []
        start = 0

        while start < len(text):
            end = min(start + self.chunk_size, len(text))

            # Try to find paragraph break
            if end < len(text):
                paragraph_break = text.rfind("\n\n", start, end)
                if paragraph_break > start + self.chunk_size // 2:
                    end = paragraph_break + 2
                else:
                    # Try sentence break
                    sentence_break = text.rfind(". ", start, end)
                    if sentence_break > start + self.chunk_size // 2:
                        end = sentence_break + 2
                    else:
                        # Try word break
                        word_break = text.rfind(" ", start, end)
                        if word_break > start:
                            end = word_break + 1

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            # Move start forward by chunk size minus overlap
            start = end - self.chunk_overlap
            if start >= end:
                start = end

        return chunks


class DocumentProcessor:
    """
    Document processing pipeline.

    Orchestrates the full flow: Read → Extract → Normalize → Clean → Chunk → Metadata
    """

    def __init__(
        self,
        chunk_size: int = DEFAULT_CHUNK_SIZE,
        chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
    ) -> None:
        self._normalizer = TextNormalizer()
        self._cleaner = TextCleaner()
        self._chunker = TextChunker(chunk_size, chunk_overlap)

    def process(
        self,
        file_path: Path,
        file_id: str,
        filename: str,
        source: str,
        modified_date: datetime,
        file_type: str,
    ) -> list[TextChunk]:
        """
        Process a document through the full pipeline.

        Args:
            file_path: Local path to the file
            file_id: Google Drive file ID or unique identifier
            filename: Original filename
            source: Source system (e.g., "google_drive")
            modified_date: Last modification timestamp
            file_type: Normalized file type (pdf, docx, etc.)

        Returns:
            List of TextChunk objects with metadata
        """
        logger.info(f"Processing document: {filename} ({file_type})")

        # Step 1: Read file
        raw_text = reader_registry.read(file_path, file_type)
        logger.debug(f"Extracted {len(raw_text)} characters from {filename}")

        # Step 2: Normalize
        normalized_text = self._normalizer.normalize(raw_text)

        # Step 3: Clean
        cleaned_text = self._cleaner.clean(normalized_text)

        # Step 4: Chunk
        chunks = self._chunker.chunk(cleaned_text)
        logger.info(f"Split {filename} into {len(chunks)} chunks")

        # Step 5: Generate metadata for each chunk
        total_chunks = len(chunks)
        text_chunks = []

        for idx, chunk_content in enumerate(chunks):
            metadata = DocumentMetadata(
                file_id=file_id,
                filename=filename,
                source=source,
                modified_date=modified_date,
                chunk_id=idx,
                file_type=file_type,
                total_chunks=total_chunks,
                char_count=len(chunk_content),
                word_count=len(chunk_content.split()),
            )
            text_chunks.append(TextChunk(content=chunk_content, metadata=metadata))

        return text_chunks

    def process_text(
        self,
        text: str,
        file_id: str,
        filename: str,
        source: str,
        modified_date: datetime,
        file_type: str,
    ) -> list[TextChunk]:
        """
        Process raw text directly (for in-memory or streamed content).

        Args:
            text: Raw text content
            file_id: Unique identifier
            filename: Original filename
            source: Source system
            modified_date: Last modification timestamp
            file_type: File type

        Returns:
            List of TextChunk objects
        """
        normalized_text = self._normalizer.normalize(text)
        cleaned_text = self._cleaner.clean(normalized_text)
        chunks = self._chunker.chunk(cleaned_text)

        total_chunks = len(chunks)
        text_chunks = []

        for idx, chunk_content in enumerate(chunks):
            metadata = DocumentMetadata(
                file_id=file_id,
                filename=filename,
                source=source,
                modified_date=modified_date,
                chunk_id=idx,
                file_type=file_type,
                total_chunks=total_chunks,
                char_count=len(chunk_content),
                word_count=len(chunk_content.split()),
            )
            text_chunks.append(TextChunk(content=chunk_content, metadata=metadata))

        return text_chunks
