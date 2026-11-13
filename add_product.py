from database import create_tables, add_product

create_tables()

add_product(
    name="Brawl Stars Assistant",
    description="30-day access to game statistics and match analysis",
    price=10,
    duration_days=30
)

print("Product added successfully!")
