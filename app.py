from flask import Flask, send_from_directory, jsonify, request
from database import connect, create_tables
import os

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

create_tables()

@app.route("/")
def home():
    return send_from_directory(BASE_DIR, "index.html")

@app.route("/api/status")
def status():
    db = connect()
    cursor = db.cursor()
    cursor.execute("SELECT COUNT(*) FROM users")
    users = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM products WHERE active = 1")
    products = cursor.fetchone()[0]
    db.close()

    return jsonify({
        "status": "online",
        "database": "connected",
        "users": users,
        "products": products
    })

@app.route("/api/products")
def get_products():
    db = connect()
    cursor = db.cursor()
    cursor.execute("""
        SELECT id, name, description, price, duration_days
        FROM products
        WHERE active = 1
        ORDER BY id DESC
    """)
    rows = cursor.fetchall()
    db.close()

    products = [
        {
            "id": row[0],
            "name": row[1],
            "description": row[2],
            "price": row[3],
            "duration_days": row[4]
        }
        for row in rows
    ]
    return jsonify(products)
@app.route("/api/products", methods=["POST"])
def add_new_product():
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()
    description = str(data.get("description", "")).strip()

    try:
        price = int(data.get("price"))
        duration = int(data.get("duration_days", 30))
    except (TypeError, ValueError):
        return jsonify({"error": "Invalid price or duration"}), 400

    if not name or price <= 0 or duration <= 0:
        return jsonify({"error": "Invalid product data"}), 400

    db = connect()
    cursor = db.cursor()

    cursor.execute("""
        INSERT INTO products (name, description, price, duration_days)
        VALUES (?, ?, ?, ?)
    """, (name, description, price, duration))

    product_id = cursor.lastrowid
    db.commit()
    db.close()

    return jsonify({
        "success": True,
        "id": product_id,
        "message": "Product added successfully"
    }), 201
@app.route("/api/products/<int:product_id>", methods=["DELETE"])
def delete_product(product_id):
    db = connect()
    cursor = db.cursor()

    cursor.execute(
        "UPDATE products SET active = 0 WHERE id = ? AND active = 1",
        (product_id,)
    )

    deleted = cursor.rowcount
    db.commit()
    db.close()

    if deleted == 0:
        return jsonify({"error": "Product not found"}), 404

    return jsonify({"success": True})
@app.route("/<path:filename>")
def files(filename):
    return send_from_directory(BASE_DIR, filename)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
