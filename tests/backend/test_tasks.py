"""
Tests for task API endpoints (the Tasks panel in the app header).
"""
import pytest

import main


@pytest.fixture(autouse=True)
def clear_tasks():
    """Tasks live in a module-level list and counter, so reset both around every test."""
    main.tasks.clear()
    main.task_sequence = 0
    yield
    main.tasks.clear()
    main.task_sequence = 0


def _create(client, title="Check Q4 stock", priority="high", due="2025-10-08"):
    return client.post("/api/tasks", json={"title": title, "priority": priority, "dueDate": due})


class TestTaskEndpoints:
    """Test suite for task-related endpoints."""

    def test_get_all_tasks_empty(self, client):
        """Test that the task list starts empty."""
        response = client.get("/api/tasks")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_task(self, client):
        """Test creating a task returns it with an id and pending status."""
        response = _create(client)
        assert response.status_code == 201

        task = response.json()
        assert task["id"] == "task-1"
        assert task["title"] == "Check Q4 stock"
        assert task["priority"] == "high"
        assert task["dueDate"] == "2025-10-08"
        assert task["status"] == "pending"

    def test_task_ids_are_strings(self, client):
        """Test ids are strings so they cannot collide with the client's numeric sample task ids."""
        task = _create(client).json()
        assert isinstance(task["id"], str)

    def test_get_tasks_newest_first(self, client):
        """Test that tasks are listed newest first."""
        _create(client, title="First")
        _create(client, title="Second")

        data = client.get("/api/tasks").json()
        assert [t["title"] for t in data] == ["Second", "First"]

    def test_create_task_trims_title(self, client):
        """Test that surrounding whitespace is removed from the title."""
        task = _create(client, title="  Approve order  ").json()
        assert task["title"] == "Approve order"

    def test_create_task_blank_title(self, client):
        """Test that a blank title is rejected."""
        response = _create(client, title="   ")
        assert response.status_code == 400
        assert "title" in response.json()["detail"].lower()

    def test_create_task_invalid_priority(self, client):
        """Test that an unknown priority is rejected."""
        response = _create(client, priority="urgent")
        assert response.status_code == 400
        assert "priority" in response.json()["detail"].lower()

    def test_create_task_invalid_due_date(self, client):
        """Test that a malformed due date is rejected."""
        response = _create(client, due="10/08/2025")
        assert response.status_code == 400
        assert "date" in response.json()["detail"].lower()

    def test_create_task_missing_due_date(self, client):
        """Test that a missing due date fails request validation."""
        response = client.post("/api/tasks", json={"title": "No date"})
        assert response.status_code == 422

    def test_toggle_task(self, client):
        """Test that PATCH flips status pending -> completed -> pending."""
        task_id = _create(client).json()["id"]

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.status_code == 200
        assert response.json()["status"] == "completed"

        response = client.patch(f"/api/tasks/{task_id}")
        assert response.json()["status"] == "pending"

    def test_toggle_nonexistent_task(self, client):
        """Test toggling a task that doesn't exist."""
        response = client.patch("/api/tasks/task-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_delete_task(self, client):
        """Test deleting a task removes it from the list."""
        task_id = _create(client).json()["id"]

        response = client.delete(f"/api/tasks/{task_id}")
        assert response.status_code == 200
        assert client.get("/api/tasks").json() == []

    def test_delete_nonexistent_task(self, client):
        """Test deleting a task that doesn't exist."""
        response = client.delete("/api/tasks/task-999")
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_ids_not_reused_after_delete(self, client):
        """Test that deleting a task does not let a new task reuse its id."""
        first = _create(client, title="First").json()
        second = _create(client, title="Second").json()
        client.delete(f"/api/tasks/{second['id']}")

        third = _create(client, title="Third").json()
        assert third["id"] not in (first["id"], second["id"])
