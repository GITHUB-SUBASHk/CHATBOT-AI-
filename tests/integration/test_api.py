"""Integration tests for API endpoints."""

import pytest


class TestHealthEndpoints:
    """Tests for health and status endpoints."""

    @pytest.mark.asyncio
    async def test_health_check(self, client):
        """Test health endpoint returns 200."""
        response = await client.get("/api/v1/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data

    @pytest.mark.asyncio
    async def test_status_endpoint(self, client):
        """Test status endpoint returns system info."""
        response = await client.get("/api/v1/status")

        assert response.status_code == 200
        data = response.json()
        assert "database_connected" in data
        assert "total_documents" in data


class TestChatEndpoint:
    """Tests for chat endpoint."""

    @pytest.mark.asyncio
    async def test_chat_not_found(self, client):
        """Test chat with no matching FAQ returns NOT_FOUND."""
        response = await client.post(
            "/api/v1/chat",
            json={"query": "xyznonexistentquery123"}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["answer"] == "NOT_FOUND"
        assert data["source"] == "pending"

    @pytest.mark.asyncio
    async def test_chat_validation(self, client):
        """Test chat request validation."""
        # Empty query
        response = await client.post(
            "/api/v1/chat",
            json={"query": ""}
        )
        assert response.status_code == 422

        # Query too long
        response = await client.post(
            "/api/v1/chat",
            json={"query": "x" * 2001}
        )
        assert response.status_code == 422


class TestDocumentsEndpoint:
    """Tests for document endpoints."""

    @pytest.mark.asyncio
    async def test_list_documents_empty(self, client):
        """Test listing documents when none exist."""
        response = await client.get("/api/v1/documents")

        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    @pytest.mark.asyncio
    async def test_get_document_not_found(self, client):
        """Test getting non-existent document."""
        response = await client.get("/api/v1/documents/nonexistent-id")

        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_document_not_found(self, client):
        """Test deleting non-existent document."""
        response = await client.delete("/api/v1/documents/nonexistent-id")

        assert response.status_code == 404


class TestSyncEndpoint:
    """Tests for sync endpoint."""

    @pytest.mark.asyncio
    async def test_trigger_sync_no_auth(self, client):
        """Test sync fails without Google auth configured."""
        response = await client.post(
            "/api/v1/sync",
            json={"full_sync": False}
        )

        # Should return 500 or 503 due to missing credentials
        assert response.status_code in [500, 503]
