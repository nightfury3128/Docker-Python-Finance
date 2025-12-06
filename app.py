from flask import Flask, request, jsonify, render_template
from plaid import Client
import psycopg2
import os
import requests

app = Flask(__name__)

PLAID_CLIENT_ID = os.getenv("PLAID_CLIENT_ID")
PLAID_SECRET = os.getenv("PLAID_SECRET")
PLAID_ENV = os.getenv("PLAID_ENV", "development")
DATABASE_URL = os.getenv("DATABASE_URL")
DISCORD_WEBHOOK_URL = os.getenv("DISCORD_WEBHOOK_URL")

plaid = Client(
    client_id=PLAID_CLIENT_ID,
    secret=PLAID_SECRET,
    environment=PLAID_ENV
)

# -------------------------
# Database helper
# -------------------------
def get_db():
    return psycopg2.connect(DATABASE_URL)

# -------------------------
# Serve Plaid Link UI
# -------------------------
@app.route("/")
def index():
    return render_template("link.html")

# -------------------------
# Create link token
# -------------------------
@app.route("/create_link_token")
def create_link_token():
    token = plaid.LinkToken.create({
        "user": {"client_user_id": "user-123"},
        "client_name": "Finance Automation",
        "products": ["transactions"],
        "country_codes": ["US"],
        "language": "en",
        "webhook": "http://python:5000/webhook"
    })
    return jsonify(token)

# -------------------------
# Exchange public_token for access_token
# -------------------------
@app.route("/exchange_public_token", methods=["POST"])
def exchange():
    data = request.json
    public_token = data["public_token"]
    bank_name = data.get("bank_name", "unknown")

    exchange = plaid.Item.public_token.exchange(public_token)
    access_token = exchange["access_token"]
    item_id = exchange["item_id"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO plaid_items (item_id, access_token, bank_name)
        VALUES (%s, %s, %s)
        ON CONFLICT (item_id) DO UPDATE
        SET access_token = EXCLUDED.access_token, updated_at = NOW()
    """, (item_id, access_token, bank_name))
    conn.commit()
    cur.close()
    conn.close()

    return "ok"

# -------------------------
# Webhook for relinking
# -------------------------
@app.route("/webhook", methods=["POST"])
def webhook():
    webhook_type = request.json.get("webhook_code")

    if webhook_type == "ITEM_LOGIN_REQUIRED":
        requests.post(DISCORD_WEBHOOK_URL, json={
            "content": "⚠️ Your bank needs to be relinked! Go to the Python Link UI."
        })

    return "ok"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
