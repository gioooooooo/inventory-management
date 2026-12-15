"""
Tests for purchase order API endpoints (Create PO / View PO on dashboard shortages).
"""
import pytest

import main


@pytest.fixture(autouse=True)
def reset_purchase_orders():
    """Purchase orders live in a module-level list loaded from JSON; restore it around every test."""
    original = list(main.purchase_orders)
    yield
    main.purchase_orders[:] = original


@pytest.fixture
def backlog_item(client):
    """A backlog item that has no purchase order yet."""
    items = client.get("/api/backlog").json()
    item = next(i for i in items if not i["has_purchase_order"])
    return item


def _po_body(backlog_item_id, **overrides):
    body = {
        "backlog_item_id": backlog_item_id,
        "supplier_name": "Acme Components",
        "quantity": 350,
        "unit_cost": 8.25,
        "expected_delivery_date": "2025-11-15",
        "notes": "Expedite",
    }
    body.update(overrides)
    return body


class TestPurchaseOrderEndpoints:
    """Test suite for purchase-order-related endpoints."""

    def test_backlog_items_include_purchase_order_id(self, client):
        """Test that backlog items carry purchase_order_id for the dashboard button."""
        data = client.get("/api/backlog").json()
        assert len(data) > 0
        for item in data:
            assert "purchase_order_id" in item
            assert "has_purchase_order" in item

    def test_create_purchase_order(self, client, backlog_item):
        """Test creating a purchase order for a backlog item."""
        response = client.post("/api/purchase-orders", json=_po_body(backlog_item["id"]))
        assert response.status_code == 201

        po = response.json()
        assert po["id"].startswith("PO-")
        assert po["backlog_item_id"] == backlog_item["id"]
        assert po["supplier_name"] == "Acme Components"
        assert po["quantity"] == 350
        assert abs(po["unit_cost"] - 8.25) < 0.01
        assert po["expected_delivery_date"] == "2025-11-15"
        assert po["status"] == "Pending"
        assert "T" in po["created_date"]
        assert po["notes"] == "Expedite"

    def test_backlog_reflects_new_purchase_order(self, client, backlog_item):
        """Test that the backlog item reports its purchase order after creation."""
        po = client.post("/api/purchase-orders", json=_po_body(backlog_item["id"])).json()

        items = client.get("/api/backlog").json()
        updated = next(i for i in items if i["id"] == backlog_item["id"])
        assert updated["has_purchase_order"] is True
        assert updated["purchase_order_id"] == po["id"]

    def test_get_purchase_order_by_backlog_item(self, client, backlog_item):
        """Test fetching the purchase order for a backlog item."""
        created = client.post("/api/purchase-orders", json=_po_body(backlog_item["id"])).json()

        response = client.get(f"/api/purchase-orders/{backlog_item['id']}")
        assert response.status_code == 200
        assert response.json() == created

    def test_get_nonexistent_purchase_order(self, client):
        """Test fetching a purchase order for a backlog item that has none."""
        response = client.get("/api/purchase-orders/nonexistent-999")
        assert response.status_code == 404
        assert "detail" in response.json()

    def test_create_purchase_order_unknown_backlog_item(self, client):
        """Test that a purchase order for an unknown backlog item is rejected."""
        response = client.post("/api/purchase-orders", json=_po_body("nonexistent-999"))
        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    def test_create_duplicate_purchase_order(self, client, backlog_item):
        """Test that a second purchase order for the same backlog item is rejected."""
        client.post("/api/purchase-orders", json=_po_body(backlog_item["id"]))
        response = client.post("/api/purchase-orders", json=_po_body(backlog_item["id"]))
        assert response.status_code == 409

    @pytest.mark.parametrize("overrides, word", [
        ({"supplier_name": "  "}, "supplier"),
        ({"quantity": 0}, "quantity"),
        ({"unit_cost": -1}, "cost"),
        ({"expected_delivery_date": "15/11/2025"}, "date"),
    ])
    def test_create_purchase_order_invalid_input(self, client, backlog_item, overrides, word):
        """Test that invalid purchase order fields are rejected with a clear message."""
        response = client.post("/api/purchase-orders", json=_po_body(backlog_item["id"], **overrides))
        assert response.status_code == 400
        assert word in response.json()["detail"].lower()

    def test_purchase_order_ids_are_sequential(self, client):
        """Test that purchase order ids increase with each order."""
        items = [i for i in client.get("/api/backlog").json() if not i["has_purchase_order"]]
        assert len(items) >= 2

        first = client.post("/api/purchase-orders", json=_po_body(items[0]["id"])).json()
        second = client.post("/api/purchase-orders", json=_po_body(items[1]["id"])).json()
        assert first["id"] != second["id"]
        assert int(second["id"].split("-")[1]) == int(first["id"].split("-")[1]) + 1
