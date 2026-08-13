import io
import pandas as pd
from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import Response
from typing import Dict, Any, List
from database import execute_query, execute_commit, execute_many
from sample_data import seed_sample_data
from ml_model import train_and_forecast_all_products

router = APIRouter(prefix="/api", tags=["Sales"])

@router.post("/upload-csv")
async def upload_sales_csv(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files are supported.")
    
    contents = await file.read()
    try:
        df = pd.read_csv(io.BytesIO(contents))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV file: {str(e)}")
    
    # 1. Header Validation
    required_cols = {"Date", "Product", "Quantity"}
    df_cols_lower = {col.strip().lower(): col for col in df.columns}
    
    missing_cols = []
    if "date" not in df_cols_lower:
        missing_cols.append("Date")
    if "product" not in df_cols_lower:
        missing_cols.append("Product")
    if "quantity" not in df_cols_lower:
        missing_cols.append("Quantity")
        
    if missing_cols:
        return {
            "status": "error",
            "valid": False,
            "message": f"CSV is missing required headers: {', '.join(missing_cols)}.",
            "errors": [f"Missing required column: {col}" for col in missing_cols],
            "records_imported": 0
        }

    # Map column names
    date_col = df_cols_lower["date"]
    prod_col = df_cols_lower["product"]
    qty_col = df_cols_lower["quantity"]
    price_col = df_cols_lower.get("price", None)
    cat_col = df_cols_lower.get("category", None)

    errors = []
    warnings = []
    valid_rows = []
    
    # 2. Row by Row Validation
    for idx, row in df.iterrows():
        row_num = idx + 2 # Header is line 1
        
        # Check missing date
        raw_date = row[date_col]
        if pd.isna(raw_date) or str(raw_date).strip() == "":
            errors.append(f"Row {row_num}: Date is missing.")
            continue
        try:
            parsed_date = pd.to_datetime(raw_date).strftime("%Y-%m-%d")
        except Exception:
            errors.append(f"Row {row_num}: Invalid date format '{raw_date}'. Use YYYY-MM-DD.")
            continue

        # Check product
        prod_val = str(row[prod_col]).strip() if not pd.isna(row[prod_col]) else ""
        if not prod_val:
            errors.append(f"Row {row_num}: Product name is missing.")
            continue

        # Check quantity
        raw_qty = row[qty_col]
        try:
            qty_val = int(raw_qty)
            if qty_val < 0:
                errors.append(f"Row {row_num}: Quantity cannot be negative ({qty_val}).")
                continue
        except Exception:
            errors.append(f"Row {row_num}: Invalid quantity '{raw_qty}'. Must be an integer.")
            continue

        # Price
        price_val = 50.0
        if price_col and not pd.isna(row[price_col]):
            try:
                price_val = float(row[price_col])
            except Exception:
                warnings.append(f"Row {row_num}: Invalid price '{row[price_col]}', defaulting to 50.0.")
                
        # Category
        cat_val = "General"
        if cat_col and not pd.isna(row[cat_col]):
            cat_val = str(row[cat_col]).strip()

        valid_rows.append((parsed_date, prod_val, cat_val, qty_val, price_val))

    # Check for duplicates
    row_tuples = [(r[0], r[1]) for r in valid_rows]
    if len(row_tuples) != len(set(row_tuples)):
        warnings.append(f"Detected {len(row_tuples) - len(set(row_tuples))} duplicate date-product entries.")

    if not valid_rows:
        return {
            "status": "error",
            "valid": False,
            "message": "No valid rows found in CSV.",
            "errors": errors,
            "warnings": warnings,
            "records_imported": 0
        }

    # Clear old sales and insert new valid rows
    execute_commit("DELETE FROM sales_records")
    
    db_insert_rows = [(r[0], r[1], r[2], r[3], r[4]) for r in valid_rows]
    execute_many('''
        INSERT INTO sales_records (date, product_name, category, quantity, price)
        VALUES (?, ?, ?, ?, ?)
    ''', db_insert_rows)

    # Automatically create missing inventory entries if not existent
    unique_products = set(r[1] for r in valid_rows)
    for prod in unique_products:
        execute_commit('''
            INSERT OR IGNORE INTO inventory_items (product_name, category, current_stock, safety_stock, lead_time_days, unit_cost, selling_price)
            VALUES (?, 'General', 100, 30, 2, 30.0, 50.0)
        ''', (prod,))

    # Trigger ML forecast training
    train_and_forecast_all_products()

    return {
        "status": "success",
        "valid": True,
        "filename": file.filename,
        "total_rows_processed": len(df),
        "records_imported": len(valid_rows),
        "products_found": list(unique_products),
        "errors": errors[:10], # Cap display error count
        "warnings": warnings[:10],
        "message": f"Successfully validated and imported {len(valid_rows)} sales records across {len(unique_products)} products."
    }

@router.get("/historical-sales")
def get_historical_sales():
    rows = execute_query('''
        SELECT date, product_name, category, quantity, price
        FROM sales_records
        ORDER BY date ASC
    ''')
    if not rows:
        return {"data": [], "summary": {}}

    df = pd.DataFrame(rows)
    
    # Calculate per-product summary
    summary_by_product = []
    for prod_name, group in df.groupby("product_name"):
        avg_daily = round(group["quantity"].mean(), 1)
        total_sales = int(group["quantity"].sum())
        peak_day = group.loc[group["quantity"].idxmax()]
        
        # Calculate trend (compare last 14 days vs previous 14 days)
        g_sorted = group.sort_values("date")
        if len(g_sorted) >= 14:
            recent_avg = g_sorted.tail(7)["quantity"].mean()
            prev_avg = g_sorted.iloc[-14:-7]["quantity"].mean()
            if recent_avg > prev_avg * 1.05:
                trend = "Increasing 📈"
            elif recent_avg < prev_avg * 0.95:
                trend = "Decreasing 📉"
            else:
                trend = "Stable ➡️"
        else:
            trend = "Stable ➡️"

        summary_by_product.append({
            "product_name": prod_name,
            "total_sales_units": total_sales,
            "average_daily_sales": avg_daily,
            "weekly_average_sales": round(avg_daily * 7, 1),
            "peak_daily_sales": int(peak_day["quantity"]),
            "peak_date": peak_day["date"],
            "trend": trend
        })

    return {
        "data": rows,
        "summary": summary_by_product
    }

@router.post("/seed-sample-data")
def trigger_seed_sample_data():
    record_count = seed_sample_data()
    forecast_res = train_and_forecast_all_products()
    return {
        "status": "success",
        "records_seeded": record_count,
        "forecast_status": forecast_res["status"],
        "metrics": forecast_res.get("metrics", {})
    }

@router.get("/download-sample-csv")
def download_sample_csv():
    sales = execute_query("SELECT date, product_name as Product, category as Category, quantity as Quantity, price as Price FROM sales_records ORDER BY date ASC LIMIT 200")
    if not sales:
        seed_sample_data()
        sales = execute_query("SELECT date, product_name as Product, category as Category, quantity as Quantity, price as Price FROM sales_records ORDER BY date ASC LIMIT 200")
    
    df = pd.DataFrame(sales)
    df.rename(columns={"date": "Date"}, inplace=True)
    csv_data = df.to_csv(index=False)
    return Response(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=stocksense_sample_sales.csv"}
    )

