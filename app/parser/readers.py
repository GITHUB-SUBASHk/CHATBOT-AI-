"""
Document readers for various file formats.

Architecture Decision:
- Strategy pattern: each reader implements a common interface
- Readers return normalized plain text
- Each reader handles its own error cases gracefully
- No dependencies between readers
- All readers are stateless and thread-safe
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from app.utils.exceptions import DocumentParseError
from app.utils.logging_config import get_logger

logger = get_logger(__name__)


class DocumentReader(ABC):
    """Abstract base class for document readers."""

    @property
    @abstractmethod
    def supported_types(self) -> list[str]:
        """List of supported file extensions/MIME types."""
        pass

    @abstractmethod
    def read(self, file_path: Path) -> str:
        """
        Read and extract text from a file.

        Args:
            file_path: Path to the file

        Returns:
            Extracted plain text

        Raises:
            DocumentParseError: If reading fails
        """
        pass


class PDFReader(DocumentReader):
    """Reader for PDF files using PyPDF2."""

    @property
    def supported_types(self) -> list[str]:
        return ["pdf", "application/pdf"]

    def read(self, file_path: Path) -> str:
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            text_parts = []

            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

            return "\n".join(text_parts)
        except Exception as e:
            logger.error(f"Failed to read PDF {file_path}: {e}")
            raise DocumentParseError(f"PDF read failed: {e}") from e


class WordReader(DocumentReader):
    """Reader for DOCX files using python-docx."""

    @property
    def supported_types(self) -> list[str]:
        return ["docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"]

    def read(self, file_path: Path) -> str:
        try:
            from docx import Document as DocxDocument

            doc = DocxDocument(str(file_path))
            paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
            return "\n".join(paragraphs)
        except Exception as e:
            logger.error(f"Failed to read Word doc {file_path}: {e}")
            raise DocumentParseError(f"Word read failed: {e}") from e


class ExcelReader(DocumentReader):
    """Reader for XLSX files using openpyxl."""

    @property
    def supported_types(self) -> list[str]:
        return ["xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"]

    def read(self, file_path: Path) -> str:
        try:
            from openpyxl import load_workbook

            wb = load_workbook(str(file_path), data_only=True)
            text_parts = []

            for sheet_name in wb.sheetnames:
                sheet = wb[sheet_name]
                text_parts.append(f"--- Sheet: {sheet_name} ---")

                for row in sheet.iter_rows(values_only=True):
                    row_text = " | ".join(str(cell) for cell in row if cell is not None)
                    if row_text.strip():
                        text_parts.append(row_text)

                text_parts.append("")

            return "\n".join(text_parts)
        except Exception as e:
            logger.error(f"Failed to read Excel {file_path}: {e}")
            raise DocumentParseError(f"Excel read failed: {e}") from e


class TextReader(DocumentReader):
    """Reader for plain text files."""

    @property
    def supported_types(self) -> list[str]:
        return ["txt", "text/plain", "text/markdown", "md"]

    def read(self, file_path: Path) -> str:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return f.read()
        except UnicodeDecodeError:
            # Fallback to latin-1 if UTF-8 fails
            try:
                with open(file_path, "r", encoding="latin-1") as f:
                    return f.read()
            except Exception as e:
                logger.error(f"Failed to read text file {file_path}: {e}")
                raise DocumentParseError(f"Text read failed: {e}") from e
        except Exception as e:
            logger.error(f"Failed to read text file {file_path}: {e}")
            raise DocumentParseError(f"Text read failed: {e}") from e


class GoogleDocReader(DocumentReader):
    """Reader for exported Google Docs (plain text export)."""

    @property
    def supported_types(self) -> list[str]:
        return ["gdoc", "application/vnd.google-apps.document"]

    def read(self, file_path: Path) -> str:
        # Google Docs are exported as plain text, so use TextReader
        return TextReader().read(file_path)


class GoogleSheetReader(DocumentReader):
    """Reader for exported Google Sheets (CSV export)."""

    @property
    def supported_types(self) -> list[str]:
        return ["gsheet", "application/vnd.google-apps.spreadsheet"]

    def read(self, file_path: Path) -> str:
        # Google Sheets are exported as CSV, so use TextReader
        return TextReader().read(file_path)


class ReaderRegistry:
    """
    Registry for document readers.

    Provides a central point to register and retrieve readers by file type.
    """

    def __init__(self) -> None:
        self._readers: dict[str, DocumentReader] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register all built-in readers."""
        readers = [
            PDFReader(),
            WordReader(),
            ExcelReader(),
            TextReader(),
            GoogleDocReader(),
            GoogleSheetReader(),
        ]
        for reader in readers:
            self.register(reader)

    def register(self, reader: DocumentReader) -> None:
        """Register a reader for its supported types."""
        for file_type in reader.supported_types:
            self._readers[file_type.lower()] = reader
        logger.debug(f"Registered reader {type(reader).__name__}")

    def get_reader(self, file_type: str) -> DocumentReader:
        """
        Get the appropriate reader for a file type.

        Args:
            file_type: File extension or MIME type

        Returns:
            DocumentReader instance

        Raises:
            DocumentParseError: If no reader is found
        """
        file_type = file_type.lower()
        reader = self._readers.get(file_type)

        if reader is None:
            # Try to find by partial match
            for key, r in self._readers.items():
                if file_type in key or key in file_type:
                    reader = r
                    break

        if reader is None:
            available = list(self._readers.keys())
            raise DocumentParseError(
                f"No reader found for file type: {file_type}. "
                f"Available: {available}"
            )

        return reader

    def read(self, file_path: Path, file_type: str | None = None) -> str:
        """
        Convenience method to read a file.

        Args:
            file_path: Path to the file
            file_type: Optional file type override (auto-detected from extension if not provided)

        Returns:
            Extracted plain text
        """
        if file_type is None:
            file_type = file_path.suffix.lstrip(".")

        reader = self.get_reader(file_type)
        return reader.read(file_path)


# Global registry instance
reader_registry = ReaderRegistry()
