import os
import secrets
import json
import requests
from flask import Flask, request, jsonify, session, redirect, url_for, render_template 
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
# ... (rest of your imports)
from werkzeug.security import generate_password_hash, check_password_hash

# --- DATABASE CONFIGURATION ----------------------------------------------------
# NOTE: The database 'travel_auth' must exist in MySQL Workbench.
# Format: mysql+pymysql://user:password@host/database
# Using the confirmed password and the fixed IPv4 address.
DB_URI = 'mysql+pymysql://root:Vedanshu2008@127.0.0.1:3306/travel_auth'

# --- API CONFIGURATION ---------------------------------------------------------
# PASTE YOUR ACTUAL GEMINI API KEY HERE:
GEMINI_API_KEY = "AIzaSyBW4Jvhia8-rmsAPxFHHQRyJPqkteBFUUk" # <--- CHECK THIS LINE CAREFULLY!
GEMINI_API_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-09-2025:generateContent"


# --- FLASK APP SETUP -----------------------------------------------------------

app = Flask(__name__)
app.secret_key = secrets.token_hex(24) 
CORS(app, supports_credentials=True)

# Configure SQLAlchemy
app.config['SQLALCHEMY_DATABASE_URI'] = DB_URI
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# --- DATABASE MODEL ------------------------------------------------------------

class User(db.Model):
    """Defines the structure of the users table."""
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    created_at = db.Column(db.DateTime, default=db.func.current_timestamp())

# --- DATABASE INITIALIZATION ---------------------------------------------------

def init_db():
    """Ensures the necessary 'users' table exists using Flask-SQLAlchemy."""
    print("INFO: Attempting database connection and table creation...")
    try:
        # Create tables if they don't exist
        with app.app_context():
            db.create_all()
        print("SUCCESS: Database initialized: 'users' table ensured.")
    except Exception as e:
        print(f"FATAL: Database initialization failed. Check credentials and MySQL service status.")
        print(f"ERROR DETAILS: {e}")

# Run database initialization when the app starts
with app.app_context():
    init_db()


# --- AUTHENTICATION ROUTES (Unchanged) ------------------------------------------

@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    # Use email prefix as temporary username for simplicity
    username = email.split('@')[0] if email else None

    if not all([username, email, password]):
        return jsonify({"success": False, "message": "Missing username, email, or password"}), 400

    # Check if user already exists
    if User.query.filter_by(email=email).first():
        return jsonify({"success": False, "message": "Email already registered."}), 409

    password_hash = generate_password_hash(password)
    
    new_user = User(username=username, email=email, password_hash=password_hash)
    
    try:
        db.session.add(new_user)
        db.session.commit()
        
        # Automatically log the user in after successful registration
        session['user_id'] = new_user.id
        session['username'] = username
        
        return jsonify({"success": True, "message": "Registration successful. Logged in.", "email": email}), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({"success": False, "message": f"Database error during registration."}), 500

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    # Use email prefix as temporary username for simplicity
    username = email.split('@')[0] if email else None

    if not all([email, password]):
        return jsonify({"success": False, "message": "Missing email or password"}), 400

    user = User.query.filter_by(email=email).first()
    
    if user and check_password_hash(user.password_hash, password):
        # Password matches, set session variables
        session['user_id'] = user.id
        session['username'] = user.username
        
        return jsonify({"success": True, "message": "Login successful.", "email": email}), 200
    else:
        return jsonify({"success": False, "message": "Invalid email or password"}), 401
            
@app.route('/api/logout', methods=['POST'])
def logout():
    session.pop('user_id', None)
    session.pop('username', None)
    return jsonify({"success": True, "message": "Logged out successfully"}), 200

@app.route('/api/status', methods=['GET'])
def status():
    """Checks the authentication status of the user."""
    if 'user_id' in session:
        return jsonify({
            "success": True,
            "is_logged_in": True,
            "username": session.get('username')
        }), 200
    else:
        return jsonify({
            "success": True,
            "is_logged_in": False
        }), 200

@app.route('/api/protected', methods=['GET'])
def protected():
    """Example of a protected endpoint."""
    if 'user_id' not in session:
        return jsonify({"success": False, "message": "Unauthorized access. Please log in."}), 403
    
    return jsonify({
        "success": True,
        "message": f"Welcome, {session.get('username')}! This is protected data.",
        "user_id": session.get('user_id')
    }), 200

# --- GEMINI CHAT ROUTE (Updated for Key Check) ----------------------------------

@app.route('/api/chat', methods=['POST'])
def chat():
    """Handles chat requests by forwarding them to the Gemini API."""
    data = request.get_json()
    user_message = data.get('message', '')

    if not user_message:
        return jsonify({"reply": "Please provide a message."}), 400
    
    # --- Check API Key Status ---
    # NOTE: The check is now just for an empty string, assuming the user replaced the placeholder.
    if not GEMINI_API_KEY: 
        return jsonify({
            "reply": "⚠️ **API Key Error:** Please ensure your Gemini API Key is correctly pasted into the `server.py` file."
        }), 500

    system_prompt = "You are 'Soulful Journey', an expert, friendly, and helpful AI travel guide for India. Provide concise, informative, and culturally sensitive advice on Indian travel, culture, cuisine, and logistics (visas, transport). Keep responses engaging and supportive."

    payload = {
        "contents": [{"parts": [{"text": user_message}]}],
        "tools": [{"google_search": {}}],
        "systemInstruction": {"parts": [{"text": system_prompt}]},
    }

    try:
        # Use requests library for API call
        response = requests.post(
            f"{GEMINI_API_URL}?key={GEMINI_API_KEY}",
            headers={'Content-Type': 'application/json'},
            data=json.dumps(payload)
        )
        
        # Check for non-200 HTTP status (e.g., 400, 403, 500)
        if not response.ok:
            error_detail = response.json().get('error', {}).get('message', 'Unknown error detail.')
            # Provide a specific error message if the key is failing validation
            if "API_KEY_INVALID" in error_detail or response.status_code in [400, 401, 403]:
                 return jsonify({"reply": f"🚨 **API Key Check Failed (Code {response.status_code}):** The API key is likely invalid or incorrect. Please double-check it."}), 500
            
            return jsonify({"reply": f"API service unavailable (Code {response.status_code}). Detail: {error_detail}"}), 503

        result = response.json()
        
        # Extract the generated text
        candidate = result.get('candidates', [{}])[0]
        generated_text = candidate.get('content', {}).get('parts', [{}])[0].get('text', 'Sorry, I could not process that request.')

        return jsonify({"reply": generated_text}), 200

    except requests.exceptions.RequestException as e:
        print(f"Gemini API Request Failed: {e}")
        return jsonify({"reply": "API service currently unavailable due to network issues. Please try again later."}), 503
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        return jsonify({"reply": "An unexpected server error occurred."}), 500

# --- SERVE FRONTEND (NEW ROOT ROUTE) --------------------------------------------

@app.route('/')
def serve_index():
    """Serves the main application page from the 'templates' folder."""
    # NOTE: Your index.html file MUST be in a folder named 'templates' 
    # located in the same directory as server.py for this to work.
    return render_template('index.html')

# --- GEMINI CHAT ROUTE (Updated for Key Check) ----------------------------------
# ... (rest of the existing chat, authentication, and database code)

# --- RUN APP -------------------------------------------------------------------

if __name__ == '__main__':
    app.run(debug=True)
