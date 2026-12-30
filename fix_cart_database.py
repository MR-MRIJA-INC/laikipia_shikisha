from app import app, db
from sqlalchemy import inspect, text

with app.app_context():

    inspector = inspect(db.engine)

    columns = {
        column["name"]
        for column in inspector.get_columns("cart")
    }

    with db.engine.begin() as connection:

        if "product_id" not in columns:
            connection.execute(text(
                "ALTER TABLE cart ADD COLUMN product_id INTEGER"
            ))
            print("Added product_id column.")

        if "quantity" not in columns:
            connection.execute(text(
                "ALTER TABLE cart ADD COLUMN quantity INTEGER NOT NULL DEFAULT 1"
            ))
            print("Added quantity column.")

    print("Cart database migration completed successfully!")