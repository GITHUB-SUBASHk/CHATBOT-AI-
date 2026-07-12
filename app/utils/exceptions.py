"""
Custom exceptions for the application.

Architecture Decision:
- Domain exceptions separate business logic errors from infrastructure errors
- HTTP exceptions are mapped at the API layer, keeping services framework-agnostic
"""


class ChatbotException(Exception):
    """Base exception for the chatbot application."""
    pass


class AuthenticationError(ChatbotException):
    """Raised when authentication fails."""
    pass


class DriveConnectionError(ChatbotException):
    """Raised when Google Drive connection fails."""
    pass


class DocumentParseError(ChatbotException):
    """Raised when document parsing fails."""
    pass


class DocumentNotFoundError(ChatbotException):
    """Raised when a requested document is not found."""
    pass


class SyncError(ChatbotException):
    """Raised when synchronization fails."""
    pass


class FAQNotFoundError(ChatbotException):
    """Raised when FAQ lookup returns no results."""
    pass


class ConfigurationError(ChatbotException):
    """Raised when configuration is invalid."""
    pass
