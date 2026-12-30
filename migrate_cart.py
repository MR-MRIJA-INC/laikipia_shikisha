import os
import sqlite3

# Update this path if your database is stored elsewhere.
DB_PATH = os.path.join("instance", "laikipia.db")

if not os.path.exists(DB_PATH):
    DB_PATH = "laikipia.db"

if not os.path.exists(DB_PATH):
    raise FileNotFoundError("Could not locate laikipia.db")

connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

columns = [
    row[1] for row in cursor.execute("PRAGMA table_info(cart)").fetchall()
]

if "product_id" not in columns:
    cursor.execute("""
        ALTER TABLE cart
        ADD COLUMN product_id INTEGER REFERENCES product(id)
    """)

if "quantity" not in columns:
    cursor.execute("""
        ALTER TABLE cart
        ADD COLUMN quantity INTEGER NOT NULL DEFAULT 1
    """)

# Match old cart records to existing products by name.
cursor.execute("""
    UPDATE cart
    SET product_id = (
        SELECT product.id
        FROM product
        WHERE LOWER(TRIM(product.name)) = LOWER(TRIM(cart.item_name))
        LIMIT 1
    )
    WHERE product_id IS NULL
""")

connection.commit()
connection.close()

print("Cart database migration completed successfully.")