from flask import Flask, request, jsonify
from flask_cors import CORS
import pymysql
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)

# --- DB config from .env ---
DB_CONFIG = {
    "host": os.getenv("DB_HOST"),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "db": os.getenv("DB_NAME"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "cursorclass": pymysql.cursors.DictCursor,
    "charset": "utf8mb4"
}

def get_connection():
    return pymysql.connect(**DB_CONFIG)

# ---------- AUTH ----------
@app.route("/signup", methods=["POST"])
def signup():
    data = request.get_json() or {}
    full_name = data.get("full_name")
    email = data.get("email")
    password = data.get("password")
    role = data.get("role", "user").lower()

    if not all([full_name, email, password]):
        return jsonify({"error": "Missing required fields"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute(
                "INSERT INTO users (full_name, email, password, role) VALUES (%s, %s, %s, %s)",
                (full_name, email, password, role)
            )
            conn.commit()
        return jsonify({"message": "User registered successfully"}), 201
    except pymysql.err.IntegrityError as e:
        return jsonify({"error": "Email already exists", "detail": str(e)}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/login", methods=["POST"])
def login():
    data = request.get_json() or {}
    email = data.get("email")
    password = data.get("password")

    if not all([email, password]):
        return jsonify({"error": "Missing email or password"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, full_name, email, password, role FROM users WHERE email = %s", (email,))
            user = cursor.fetchone()

        if not user or user["password"] != password:
            return jsonify({"error": "Invalid credentials"}), 401

        user.pop("password", None)
        return jsonify({"message": "Login successful", "user": user}), 200
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/user/<int:user_id>", methods=["GET"])
def get_user(user_id):
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, full_name, email, role, created_at FROM users WHERE id = %s", (user_id,))
            u = cursor.fetchone()
        if not u:
            return jsonify({"error": "User not found"}), 404
        return jsonify(u)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

# ---------- LOCATIONS ----------
@app.route("/locations", methods=["GET"])
def get_locations():
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, name, address, total_slots, rate FROM locations")
            rows = cursor.fetchall()
        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

# ---------- SLOTS ----------
@app.route("/slots", methods=["GET"])
def get_slots():
    location_id = request.args.get("location_id")
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            if location_id:
                cursor.execute("SELECT id, location_id, slot_code, is_available FROM slots WHERE location_id = %s", (location_id,))
            else:
                cursor.execute("SELECT id, location_id, slot_code, is_available FROM slots")
            rows = cursor.fetchall()
        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route("/slots/<int:slot_id>/status", methods=["PUT"])
def update_slot_status(slot_id):
    data = request.get_json() or {}
    is_available = data.get("is_available")
    if is_available is None:
        return jsonify({"error": "is_available is required"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("UPDATE slots SET is_available = %s WHERE id = %s", (bool(is_available), slot_id))
            conn.commit()
        return jsonify({"message": "Slot status updated"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

# ---------- BOOKINGS ----------
@app.route("/bookings", methods=["POST"])
def create_booking():
    data = request.get_json() or {}
    user_id = data.get("user_id")
    slot_id = data.get("slot_id")
    vehicle_number = data.get("vehicle_number")
    duration = data.get("duration")
    total_amount = data.get("total_amount")

    if not all([user_id, slot_id, vehicle_number, duration, total_amount]):
        return jsonify({"error": "Missing booking fields"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                INSERT INTO bookings (user_id, slot_id, vehicle_number, duration, total_amount)
                VALUES (%s, %s, %s, %s, %s)
            """, (user_id, slot_id, vehicle_number, duration, total_amount))
            conn.commit()
            booking_id = cursor.lastrowid

            cursor.execute("UPDATE slots SET is_available = FALSE WHERE id = %s", (slot_id,))
            conn.commit()
        return jsonify({"message": "Booking created", "booking_id": booking_id}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()


@app.route("/bookings", methods=["GET"])
def get_bookings():
    user_id = request.args.get("user_id")
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            if user_id:
                cursor.execute("""
                    SELECT b.*, s.slot_code, l.name AS location_name
                    FROM bookings b
                    JOIN slots s ON b.slot_id = s.id
                    JOIN locations l ON s.location_id = l.id
                    WHERE b.user_id = %s
                    ORDER BY b.created_at DESC
                """, (user_id,))
            else:
                cursor.execute("""
                    SELECT b.*, s.slot_code, l.name AS location_name
                    FROM bookings b
                    JOIN slots s ON b.slot_id = s.id
                    JOIN locations l ON s.location_id = l.id
                    ORDER BY b.created_at DESC
                """)
            rows = cursor.fetchall()
        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

# ---------- PAYMENTS ----------
@app.route("/payments", methods=["POST"])
def create_payment():
    data = request.get_json() or {}
    booking_id = data.get("booking_id")
    amount = data.get("amount")
    status = data.get("status", "Paid")

    if not all([booking_id, amount]):
        return jsonify({"error": "Missing payment fields"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("INSERT INTO payments (booking_id, amount, status) VALUES (%s, %s, %s)", (booking_id, amount, status))
            conn.commit()
        return jsonify({"message": "Payment recorded"}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

@app.route("/payments", methods=["GET"])
def get_payments():
    user_id = request.args.get("user_id")
    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT p.*, b.vehicle_number, s.slot_code
                FROM payments p
                JOIN bookings b ON p.booking_id = b.id
                JOIN slots s ON b.slot_id = s.id
                WHERE b.user_id = %s
                ORDER BY p.created_at DESC
            """, (user_id,))
            rows = cursor.fetchall()
        return jsonify(rows)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        if conn:
            conn.close()

# ---------- DEV TEST ----------
@app.route("/test", methods=["POST"])
def test_query():
    data = request.get_json() or {}
    query = data.get("query")
    if not query:
        return jsonify({"error": "No query provided"}), 400

    conn = None
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            cursor.execute(query)
            if query.strip().lower().startswith("select"):
                return jsonify(cursor.fetchall())
            else:
                conn.commit()
                return jsonify({"message": "Query executed successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 400
    finally:
        if conn:
            conn.close()

@app.route("/", methods=["GET"])
def home():
    return jsonify({"message": "API is running"}), 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
