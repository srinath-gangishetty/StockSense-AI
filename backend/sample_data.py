import datetime
import random
from database import execute_commit, execute_many, execute_query, get_db_connection

PRODUCTS_CONFIG = [
    {
        "name": "Fresh Whole Milk 1L",
        "category": "Dairy",
        "base_daily_sales": 60,
        "variance": 12,
        "weekend_boost": 1.25,
        "current_stock": 180,
        "safety_stock": 50,
        "lead_time_days": 1,
        "unit_cost": 35.0,
        "selling_price": 50.0
    },
    {
        "name": "Whole Wheat Bread 400g",
        "category": "Bakery",
        "base_daily_sales": 40,
        "variance": 8,
        "weekend_boost": 1.15,
        "current_stock": 45,  # Intentional low stock -> Critical risk
        "safety_stock": 40,
        "lead_time_days": 1,
        "unit_cost": 25.0,
        "selling_price": 40.0
    },
    {
        "name": "Basmati Rice 5kg",
        "category": "Pantry",
        "base_daily_sales": 22,
        "variance": 5,
        "weekend_boost": 1.4,
        "current_stock": 210,  # Watch risk (210 vs forecast ~ 180 + safety 40 = 220)
        "safety_stock": 40,
        "lead_time_days": 3,
        "unit_cost": 320.0,
        "selling_price": 450.0
    },
    {
        "name": "Fresh Eggs 12-Pack",
        "category": "Dairy",
        "base_daily_sales": 45,
        "variance": 10,
        "weekend_boost": 1.3,
        "current_stock": 400,  # Healthy
        "safety_stock": 60,
        "lead_time_days": 2,
        "unit_cost": 60.0,
        "selling_price": 90.0
    },
    {
        "name": "Organic Red Apples 1kg",
        "category": "Produce",
        "base_daily_sales": 30,
        "variance": 6,
        "weekend_boost": 1.35,
        "current_stock": 70,  # Watch risk
        "safety_stock": 50,
        "lead_time_days": 2,
        "unit_cost": 90.0,
        "selling_price": 140.0
    },
    {
        "name": "Amul Butter 500g",
        "category": "Dairy",
        "base_daily_sales": 18,
        "variance": 4,
        "weekend_boost": 1.2,
        "current_stock": 25,  # Critical risk
        "safety_stock": 30,
        "lead_time_days": 2,
        "unit_cost": 210.0,
        "selling_price": 275.0
    },
    {
        "name": "Premium Coffee 250g",
        "category": "Beverages",
        "base_daily_sales": 12,
        "variance": 3,
        "weekend_boost": 1.1,
        "current_stock": 120,  # Healthy
        "safety_stock": 20,
        "lead_time_days": 4,
        "unit_cost": 180.0,
        "selling_price": 260.0
    },
    {
        "name": "Extra Virgin Olive Oil 1L",
        "category": "Pantry",
        "base_daily_sales": 8,
        "variance": 2,
        "weekend_boost": 1.15,
        "current_stock": 85,  # Healthy
        "safety_stock": 15,
        "lead_time_days": 5,
        "unit_cost": 650.0,
        "selling_price": 950.0
    }
]

def seed_sample_data(days: int = 90):
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Clear existing tables
    cursor.execute("DELETE FROM sales_records")
    cursor.execute("DELETE FROM inventory_items")
    cursor.execute("DELETE FROM forecast_results")
    cursor.execute("DELETE FROM model_metrics")
    
    start_date = datetime.date.today() - datetime.timedelta(days=days)
    
    sales_rows = []
    
    for product in PRODUCTS_CONFIG:
        # Insert Inventory Item
        cursor.execute('''
            INSERT OR REPLACE INTO inventory_items (
                product_name, category, current_stock, safety_stock, lead_time_days, unit_cost, selling_price
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            product["name"],
            product["category"],
            product["current_stock"],
            product["safety_stock"],
            product["lead_time_days"],
            product["unit_cost"],
            product["selling_price"]
        ))
        
        # Generate 90 days of realistic sales data
        base = product["base_daily_sales"]
        var = product["variance"]
        w_boost = product["weekend_boost"]
        
        for i in range(days):
            current_date = start_date + datetime.timedelta(days=i)
            # Day of week: 5=Sat, 6=Sun
            is_weekend = current_date.weekday() in (5, 6)
            
            # Trend factor (mild linear upward trend)
            trend = 1.0 + (i / days) * 0.15
            
            daily_qty = int((base + random.randint(-var, var)) * (w_boost if is_weekend else 1.0) * trend)
            daily_qty = max(1, daily_qty)
            
            sales_rows.append((
                current_date.strftime("%Y-%m-%d"),
                product["name"],
                product["category"],
                daily_qty,
                product["selling_price"]
            ))
            
    cursor.executemany('''
        INSERT INTO sales_records (date, product_name, category, quantity, price)
        VALUES (?, ?, ?, ?, ?)
    ''', sales_rows)
    
    conn.commit()
    conn.close()
    return len(sales_rows)

if __name__ == "__main__":
    from database import init_db
    init_db()
    total = seed_sample_data()
    print(f"Successfully seeded {total} sales records across {len(PRODUCTS_CONFIG)} products.")
