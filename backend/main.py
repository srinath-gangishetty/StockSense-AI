import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from database import init_db, execute_query
from sample_data import seed_sample_data
from ml_model import train_and_forecast_all_products
from routers import sales, forecast, inventory

app = FastAPI(
    title="StockSense AI Backend API",
    description="AI-Powered Demand Forecasting & Inventory Copilot API for DEMUX 3.0 Track 03",
    version="1.0.0"
)

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API Routers
app.include_router(sales.router)
app.include_router(forecast.router)
app.include_router(inventory.router)

@app.on_event("startup")
def on_startup():
    init_db()
    # Check if database has sales records; if empty, seed automatically
    existing_sales = execute_query("SELECT COUNT(*) as cnt FROM sales_records")
    if existing_sales and existing_sales[0]["cnt"] == 0:
        print("Database is empty. Seeding initial sample retail sales data...")
        seed_sample_data()
        train_and_forecast_all_products()
        print("Sample data seeded and initial LSTM forecast generated.")

@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": "StockSense AI", "version": "1.0.0"}

# Serve static frontend dashboard
frontend_static = os.path.join(os.path.dirname(__file__), "..", "frontend", "static")
frontend_dist = os.path.join(os.path.dirname(__file__), "..", "frontend", "dist")

if os.path.exists(frontend_static):
    app.mount("/", StaticFiles(directory=frontend_static, html=True), name="static")
elif os.path.exists(frontend_dist):
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
