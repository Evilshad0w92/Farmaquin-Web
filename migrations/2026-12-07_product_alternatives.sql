-- Product alternatives (alternos). Transitive groups stored as complete cliques:
-- every member has a row (A->B) for every other member, in both directions.
CREATE TABLE IF NOT EXISTS product_alternatives (
    product_id     INT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    alternative_id INT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    created_at     TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (product_id, alternative_id),
    CHECK (product_id <> alternative_id)
);

CREATE INDEX IF NOT EXISTS idx_product_alternatives_alternative
    ON product_alternatives (alternative_id);
