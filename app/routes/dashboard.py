from fastapi import APIRouter, HTTPException, status, Depends
from app.db.connection import get_conn
from app.core.security.deps import get_current_user
from app.utils.stock_alerts import fetch_low_stock
import psycopg2

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

@router.get("/alerts")
def get_alerts(current_user: dict = Depends(get_current_user)):
    conn = get_conn()
    if conn is None:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Error al conectar a la base de datos")
    cursor = conn.cursor()

    try:
        box_id = current_user["box_id"]

        # Products at/below minimum whose alternatives are also at/below minimum.
        # Take the 15 most critical, then show them ordered by formula.
        all_low = fetch_low_stock(cursor, box_id)
        critical = sorted(
            all_low,
            key=lambda x: (x["stock"] / x["min_stock"]) if x["min_stock"] else 0,
        )[:15]
        critical.sort(key=lambda x: ((x["formula"] or "").strip().lower() or "zzz", x["name"].lower()))
        low_stock = [
            {"formula": x["formula"], "name": x["name"], "stock": x["stock"],
             "min_stock": x["min_stock"], "status": x["status"]}
            for x in critical
        ]
        low_stock_total = len(all_low)

        # Batches expiring within the next 60 days for this branch
        cursor.execute("""
            SELECT p.name, pb.lot, pb.expiration_date, pb.qty,
                   (pb.expiration_date - CURRENT_DATE) AS days_left
            FROM product_batches pb
            JOIN products p ON p.id = pb.product_id
            JOIN boxes b    ON b.location_id = pb.location_id
            WHERE b.id = %s
              AND pb.active = true
              AND pb.expiration_date IS NOT NULL
              AND pb.expiration_date <= CURRENT_DATE + INTERVAL '60 days'
            ORDER BY pb.expiration_date ASC
            LIMIT 15
        """, (box_id,))
        expiring = [
            {
                "name": r[0],
                "lot":  r[1],
                "expiration_date": str(r[2]),
                "qty":  r[3],
                "days_left": r[4] if r[4] is not None else 0,
            }
            for r in cursor.fetchall()
        ]

        # Active discount promotions (any branch — discounts are global)
        cursor.execute("""
            SELECT d.name, d.type, d.value, d.end_date, p.name AS product_name
            FROM discounts d
            JOIN products p ON p.id = d.product_id
            WHERE d.active = true
              AND CURRENT_DATE BETWEEN d.start_date AND d.end_date
            ORDER BY d.end_date ASC
            LIMIT 10
        """)
        promotions = [
            {
                "name":         r[0],
                "type":         r[1],
                "value":        str(r[2]),
                "end_date":     str(r[3]),
                "product_name": r[4],
            }
            for r in cursor.fetchall()
        ]

        return {
            "low_stock":  low_stock,
            "low_stock_total": low_stock_total,
            "expiring":   expiring,
            "promotions": promotions,
        }

    except psycopg2.Error as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error de base de datos: {e}")
    finally:
        cursor.close()
        conn.close()
