"""
Tests for restocking API endpoints (demand forecast pricing and restock orders).
"""
from datetime import datetime, timedelta

import pytest

import main


@pytest.fixture(autouse=True)
def clear_restock_orders():
    """Restock orders live in a module-level list, so reset it around every test."""
    main.restock_orders.clear()
    yield
    main.restock_orders.clear()


def _forecasts_by_sku(client):
    response = client.get("/api/demand")
    return {f["item_sku"]: f for f in response.json()}


class TestRestockForecastData:
    """Test suite for the restocking fields on demand forecasts."""

    def test_demand_forecasts_include_restock_fields(self, client):
        """Test that every forecast has a unit cost and lead time."""
        response = client.get("/api/demand")
        assert response.status_code == 200

        data = response.json()
        assert len(data) > 0
        for forecast in data:
            assert isinstance(forecast["unit_cost"], (int, float))
            assert isinstance(forecast["lead_time_days"], int)
            assert forecast["unit_cost"] > 0
            assert forecast["lead_time_days"] > 0


class TestRestockOrderEndpoints:
    """Test suite for restock order endpoints."""

    def test_get_restock_orders_empty(self, client):
        """Test that no restock orders exist at startup."""
        response = client.get("/api/restock-orders")
        assert response.status_code == 200
        assert response.json() == []

    def test_create_restock_order(self, client):
        """Test creating a restock order with server-side pricing."""
        forecasts = _forecasts_by_sku(client)
        payload = {
            "budget": 50000,
            "items": [
                {"item_sku": "WDG-001", "quantity": 100},
                {"item_sku": "GSK-203", "quantity": 50},
            ],
        }
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        assert order["order_number"] == "RST-0001"
        assert order["status"] == "Submitted"
        assert order["budget"] == 50000
        assert len(order["items"]) == 2

        for line in order["items"]:
            forecast = forecasts[line["item_sku"]]
            assert line["item_name"] == forecast["item_name"]
            assert line["unit_cost"] == forecast["unit_cost"]
            assert abs(line["line_total"] - line["quantity"] * line["unit_cost"]) < 0.01

        expected_total = 100 * forecasts["WDG-001"]["unit_cost"] + 50 * forecasts["GSK-203"]["unit_cost"]
        assert abs(order["total_cost"] - expected_total) < 0.01

    def test_create_restock_order_ignores_client_price(self, client):
        """Test that a price sent by the client is ignored."""
        forecasts = _forecasts_by_sku(client)
        payload = {
            "budget": 50000,
            "items": [{"item_sku": "MTR-304", "quantity": 10, "unit_cost": 0.01}],
        }
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 201

        line = response.json()["items"][0]
        assert line["unit_cost"] == forecasts["MTR-304"]["unit_cost"]

    def test_restock_order_lead_time_calculation(self, client):
        """Test that lead time is the slowest item's and delivery date follows it."""
        forecasts = _forecasts_by_sku(client)
        skus = ["FLT-405", "MTR-304", "WDG-001"]
        payload = {
            "budget": 100000,
            "items": [{"item_sku": sku, "quantity": 1} for sku in skus],
        }
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 201

        order = response.json()
        expected_lead = max(forecasts[sku]["lead_time_days"] for sku in skus)
        assert order["lead_time_days"] == expected_lead

        order_date = datetime.fromisoformat(order["order_date"])
        expected_delivery = datetime.fromisoformat(order["expected_delivery"])
        assert expected_delivery - order_date == timedelta(days=expected_lead)

    def test_create_restock_order_over_budget(self, client):
        """Test that an order costing more than the budget is rejected."""
        payload = {"budget": 100, "items": [{"item_sku": "MTR-304", "quantity": 1}]}
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 400
        assert "exceeds budget" in response.json()["detail"]

    def test_create_restock_order_unknown_sku(self, client):
        """Test that an unknown SKU is rejected."""
        payload = {"budget": 1000, "items": [{"item_sku": "NOPE-999", "quantity": 1}]}
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 400
        assert "unknown" in response.json()["detail"].lower()

    def test_create_restock_order_zero_quantity(self, client):
        """Test that a zero quantity is rejected."""
        payload = {"budget": 1000, "items": [{"item_sku": "WDG-001", "quantity": 0}]}
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 400

    def test_create_restock_order_duplicate_sku(self, client):
        """Test that the same SKU twice in one order is rejected."""
        payload = {
            "budget": 10000,
            "items": [
                {"item_sku": "WDG-001", "quantity": 1},
                {"item_sku": "WDG-001", "quantity": 2},
            ],
        }
        response = client.post("/api/restock-orders", json=payload)
        assert response.status_code == 400

    def test_create_restock_order_empty_items(self, client):
        """Test that an order with no items is rejected."""
        response = client.post("/api/restock-orders", json={"budget": 1000, "items": []})
        assert response.status_code == 400

    def test_rejected_order_is_not_stored(self, client):
        """Test that a failed submission leaves the order list unchanged."""
        client.post("/api/restock-orders", json={"budget": 1, "items": [{"item_sku": "MTR-304", "quantity": 1}]})
        response = client.get("/api/restock-orders")
        assert response.json() == []

    def test_get_restock_orders_newest_first(self, client):
        """Test that submitted orders are listed newest first."""
        for qty in (1, 2):
            payload = {"budget": 10000, "items": [{"item_sku": "WDG-001", "quantity": qty}]}
            assert client.post("/api/restock-orders", json=payload).status_code == 201

        response = client.get("/api/restock-orders")
        assert response.status_code == 200

        data = response.json()
        assert [o["order_number"] for o in data] == ["RST-0002", "RST-0001"]

    def test_restock_orders_do_not_change_customer_data(self, client):
        """Test that restock orders stay out of orders and dashboard totals."""
        orders_before = client.get("/api/orders").json()
        summary_before = client.get("/api/dashboard/summary").json()

        payload = {"budget": 10000, "items": [{"item_sku": "WDG-001", "quantity": 10}]}
        assert client.post("/api/restock-orders", json=payload).status_code == 201

        assert client.get("/api/orders").json() == orders_before
        assert client.get("/api/dashboard/summary").json() == summary_before
