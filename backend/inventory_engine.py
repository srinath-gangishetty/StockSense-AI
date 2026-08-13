from typing import Dict, List, Any
from database import execute_query

def analyze_inventory_and_generate_recommendations() -> Dict[str, Any]:
    # 1. Fetch inventory items
    inventory_rows = execute_query('''
        SELECT id, product_name, category, current_stock, safety_stock, lead_time_days, unit_cost, selling_price
        FROM inventory_items
    ''')
    
    if not inventory_rows:
        return {
            "summary": {
                "total_products": 0,
                "products_at_risk": 0,
                "critical_count": 0,
                "watch_count": 0,
                "healthy_count": 0,
                "total_reorder_units": 0,
                "revenue_protected": 0.0,
                "capital_optimized": 0.0,
                "time_saved_hours": 3.5
            },
            "items": []
        }

    # 2. Fetch sum of predicted demand for next 7 days per product
    forecast_rows = execute_query('''
        SELECT product_name, SUM(predicted_quantity) as total_predicted_demand
        FROM forecast_results
        GROUP BY product_name
    ''')
    
    forecast_map = {f["product_name"]: f["total_predicted_demand"] for f in forecast_rows}

    items_analysis = []
    critical_count = 0
    watch_count = 0
    healthy_count = 0
    total_reorder_units = 0
    total_revenue_protected = 0.0
    total_capital_optimized = 0.0

    for item in inventory_rows:
        prod_name = item["product_name"]
        curr_stock = item["current_stock"]
        safety_stock = item["safety_stock"]
        unit_cost = item["unit_cost"]
        selling_price = item["selling_price"]
        
        # If no forecast exists yet, fallback to estimating from average stock
        predicted_demand = forecast_map.get(prod_name, safety_stock * 3)

        # Formula: Reorder = Max(0, Predicted Demand + Safety Stock - Current Stock)
        target_stock = predicted_demand + safety_stock
        reorder_qty = max(0, target_stock - curr_stock)

        # Risk level determination
        if curr_stock < predicted_demand:
            risk_level = "CRITICAL"
            critical_count += 1
            risk_badge = "🔴 Critical Risk"
            explanation = (
                f"{prod_name} will run out! Current stock ({curr_stock} units) is lower than "
                f"expected demand for next week ({predicted_demand} units). "
                f"Order {reorder_qty} units immediately to avoid stock-outs and lost sales."
            )
        elif curr_stock < target_stock:
            risk_level = "WATCH"
            watch_count += 1
            risk_badge = "🟡 Watch Warning"
            explanation = (
                f"{prod_name} inventory is getting tight. Current stock ({curr_stock} units) covers expected demand "
                f"({predicted_demand} units), but leaves less than your required safety buffer ({safety_stock} units). "
                f"Consider reordering {reorder_qty} units."
            )
        else:
            risk_level = "HEALTHY"
            healthy_count += 1
            risk_badge = "🟢 Healthy Stock"
            explanation = (
                f"{prod_name} has sufficient inventory! Current stock ({curr_stock} units) covers next week's expected demand "
                f"({predicted_demand} units) plus safety buffer ({safety_stock} units). No reorder needed right now."
            )

        if reorder_qty > 0:
            total_reorder_units += reorder_qty
            total_revenue_protected += reorder_qty * selling_price
        else:
            # Capital optimized by not over-purchasing surplus stock
            surplus = curr_stock - target_stock
            if surplus > 0:
                total_capital_optimized += surplus * unit_cost

        # Days of supply remaining
        avg_daily_demand = predicted_demand / 7.0 if predicted_demand > 0 else 1.0
        days_of_supply = round(curr_stock / avg_daily_demand, 1)

        items_analysis.append({
            "id": item["id"],
            "product_name": prod_name,
            "category": item["category"],
            "current_stock": curr_stock,
            "safety_stock": safety_stock,
            "lead_time_days": item["lead_time_days"],
            "predicted_next_week_demand": predicted_demand,
            "recommended_reorder_qty": reorder_qty,
            "risk_level": risk_level,
            "risk_badge": risk_badge,
            "days_of_supply": days_of_supply,
            "unit_cost": unit_cost,
            "selling_price": selling_price,
            "reorder_cost": round(reorder_qty * unit_cost, 2),
            "expected_revenue": round(reorder_qty * selling_price, 2),
            "explanation": explanation
        })

    return {
        "summary": {
            "total_products": len(items_analysis),
            "products_at_risk": critical_count + watch_count,
            "critical_count": critical_count,
            "watch_count": watch_count,
            "healthy_count": healthy_count,
            "total_reorder_recommendations": sum(1 for x in items_analysis if x["recommended_reorder_qty"] > 0),
            "total_reorder_units": total_reorder_units,
            "revenue_protected": round(total_revenue_protected, 2),
            "capital_optimized": round(total_capital_optimized, 2),
            "time_saved_hours": 3.5
        },
        "items": items_analysis
    }
