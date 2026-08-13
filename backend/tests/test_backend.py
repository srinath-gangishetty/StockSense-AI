import os
import sys
import pytest
from fastapi.testclient import TestClient

# Add parent dir to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import app
from database import init_db

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_database():
    init_db()

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "StockSense AI"

def test_seed_sample_data():
    response = client.post("/api/seed-sample-data")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "success"
    assert data["records_seeded"] > 0
    assert "forecast_status" in data

def test_get_inventory():
    client.post("/api/seed-sample-data")
    response = client.get("/api/inventory")
    assert response.status_code == 200
    data = response.json()
    assert "summary" in data
    assert "items" in data
    assert data["summary"]["total_products"] > 0

def test_reorder_recommendations():
    client.post("/api/seed-sample-data")
    response = client.get("/api/reorder-recommendations")
    assert response.status_code == 200
    data = response.json()
    assert "recommendations" in data

def test_csv_upload_invalid():
    # Upload CSV missing required columns
    bad_csv = "Item,Count\nMilk,20"
    response = client.post(
        "/api/upload-csv",
        files={"file": ("invalid.csv", bad_csv, "text/csv")}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] == False
    assert "Missing required column" in data["errors"][0]

def test_csv_upload_valid():
    valid_csv = "Date,Product,Category,Quantity,Price\n2026-07-01,Fresh Milk,Dairy,50,45\n2026-07-02,Fresh Milk,Dairy,52,45\n2026-07-03,Fresh Milk,Dairy,48,45\n"
    response = client.post(
        "/api/upload-csv",
        files={"file": ("sales.csv", valid_csv, "text/csv")}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] == True
    assert data["records_imported"] == 3
