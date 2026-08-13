import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Dict, Any, Optional
from database import execute_query, execute_commit
from inventory_engine import analyze_inventory_and_generate_recommendations

router = APIRouter(prefix="/api", tags=["Inventory"])

class InventoryUpdateRequest(BaseModel):
    current_stock: int
    safety_stock: int
    lead_time_days: Optional[int] = 2

@router.get("/inventory")
def get_inventory_status():
    return analyze_inventory_and_generate_recommendations()

@router.put("/inventory/{item_id}")
def update_inventory_item(item_id: int, payload: InventoryUpdateRequest):
    if payload.current_stock < 0 or payload.safety_stock < 0:
        raise HTTPException(status_code=400, detail="Stock values cannot be negative.")
        
    rows = execute_query("SELECT id FROM inventory_items WHERE id = ?", (item_id,))
    if not rows:
        raise HTTPException(status_code=404, detail="Inventory item not found.")

    execute_commit('''
        UPDATE inventory_items
        SET current_stock = ?, safety_stock = ?, lead_time_days = ?, last_updated = CURRENT_TIMESTAMP
        WHERE id = ?
    ''', (payload.current_stock, payload.safety_stock, payload.lead_time_days, item_id))

    return analyze_inventory_and_generate_recommendations()

@router.get("/reorder-recommendations")
def get_reorder_recommendations():
    analysis = analyze_inventory_and_generate_recommendations()
    reorder_items = [item for item in analysis["items"] if item["recommended_reorder_qty"] > 0]
    return {
        "summary": analysis["summary"],
        "recommendations": reorder_items
    }

@router.get("/business-impact")
def get_business_impact():
    analysis = analyze_inventory_and_generate_recommendations()
    return analysis["summary"]

@router.get("/export-purchase-order")
def export_purchase_order():
    analysis = analyze_inventory_and_generate_recommendations()
    reorder_items = [item for item in analysis["items"] if item["recommended_reorder_qty"] > 0]
    
    export_rows = []
    for item in reorder_items:
        export_rows.append({
            "Product": item["product_name"],
            "Category": item["category"],
            "Current Stock": item["current_stock"],
            "Predicted Demand (7 Days)": item["predicted_next_week_demand"],
            "Safety Stock Buffer": item["safety_stock"],
            "Recommended Order Qty": item["recommended_reorder_qty"],
            "Unit Cost ($)": item["unit_cost"],
            "Total Estimated Cost ($)": item["reorder_cost"],
            "Risk Level": item["risk_level"],
            "Reason": item["explanation"]
        })
        
    df = pd.DataFrame(export_rows)
    csv_data = df.to_csv(index=False)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=StockSense_Purchase_Order.csv"}
    )

