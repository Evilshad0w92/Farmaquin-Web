"""Shared low-stock logic that takes product alternatives into account.

A product is reported as "por agotarse" (or "agotado" when stock = 0) only when
its own stock is at/below its minimum AND none of its registered alternatives
at the same branch is above its own minimum. Alternatives form transitive
groups stored as complete cliques in product_alternatives (A~B, B~C => A~C).
"""


def alternatives_cover_sql(product_expr: str, location_expr: str) -> str:
    """SQL condition that is TRUE when at least one alternative of the product
    is above its minimum stock at the given location (so no alert is needed)."""
    return f"""
        EXISTS (
            SELECT 1
            FROM product_alternatives pa
            JOIN products ap          ON ap.id = pa.alternative_id AND ap.active = true
            JOIN branch_inventory abi ON abi.product_id = pa.alternative_id
                                     AND abi.location_id = {location_expr}
                                     AND abi.active = true
            WHERE pa.product_id = {product_expr}
              AND abi.stock > abi.min_stock
        )
    """


# Condition for rows aliased as bi (branch_inventory) — used by reports/alerts.
LOW_STOCK_CONDITION = f"""
    bi.stock <= bi.min_stock
    AND NOT {alternatives_cover_sql("bi.product_id", "bi.location_id")}
"""


def fetch_low_stock(cursor, box_id: int) -> list[dict]:
    """Low-stock products for the branch of this box, ordered by formula.

    Each item: name, formula, lab_name, section_name, stock, min_stock,
    price_sell, cost, status ('AGOTADO' | 'POR AGOTARSE'), alternatives (str).
    """
    cursor.execute(f"""
        SELECT p.name, COALESCE(p.formula, ''), p.lab_name, s.name,
               bi.stock, bi.min_stock, bi.price_sell, p.cost,
               COALESCE((
                   SELECT STRING_AGG(ap.name, ', ' ORDER BY ap.name)
                   FROM product_alternatives pa
                   JOIN products ap ON ap.id = pa.alternative_id AND ap.active = true
                   WHERE pa.product_id = p.id
               ), '') AS alternatives
        FROM branch_inventory bi
        JOIN products p      ON p.id = bi.product_id
        JOIN boxes b         ON b.location_id = bi.location_id
        LEFT JOIN sections s ON s.id = bi.section_id
        WHERE b.id = %s
          AND bi.active = true
          AND p.active = true
          AND p.is_service = false
          AND {LOW_STOCK_CONDITION}
        ORDER BY LOWER(COALESCE(NULLIF(TRIM(p.formula), ''), 'zzz')), LOWER(p.name)
    """, (box_id,))
    return [
        {
            "name":         r[0],
            "formula":      r[1],
            "lab_name":     r[2],
            "section_name": r[3],
            "stock":        r[4],
            "min_stock":    r[5],
            "price_sell":   r[6],
            "cost":         r[7],
            "status":       "AGOTADO" if (r[4] or 0) <= 0 else "POR AGOTARSE",
            "alternatives": r[8],
        }
        for r in cursor.fetchall()
    ]
