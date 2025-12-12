import os
import time
import json
import uuid
from decimal import Decimal, getcontext
from functools import wraps

# --- Flask & Extensions ---
from flask import (
    Flask, request, jsonify, redirect, url_for, 
    render_template, send_from_directory, session, 
    make_response, g, current_app
)
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash

# --- Core Service Imports (Must Exist in Root) ---
# DB/Auth/Config
from db_connect import db, get_pricing_rules, update_pricing_rules
from auth_service import get_user_by_id, get_user_by_username
# AI/Automation
from queue_service import enqueue_task, get_task_status
# Utils (Placeholders for now, implemented later)
# NOTE: These imports assume the files exist, which is necessary for a complete main_app
from pdf_service import generate_report_pdf 
from email_service import send_email_notification
from equipment_loan import log_equipment_usage
from session_log import log_session_metrics

# --- INITIALIZATION AND CONFIGURATION ---
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
# Load environment variables from settings.env
load_dotenv(os.path.join(ROOT_DIR, 'settings.env')) 
getcontext().prec = 4 # Set high precision for financial calculations

app = Flask(__name__, static_folder=ROOT_DIR, template_folder=ROOT_DIR)

# Flask Configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', str(uuid.uuid4())) # Use UUID for secure default
# SQLite Configuration for self-contained system
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(ROOT_DIR, 'profix_saas.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize Extensions
db.init_app(app)

# --- MIDDLEWARE & CONTEXT PROCESSORS ---

@app.before_request
def load_logged_in_user():
    """Loads user object before every request if session ID exists."""
    user_id = session.get('user_id')
    g.user = get_user_by_id(user_id) if user_id else None

def login_required(view):
    """Decorator for protecting authenticated routes."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            # If the user is not logged in, redirect to the login page
            return redirect(url_for('serve_login'))
        return view(*args, **kwargs)
    return wrapped_view

def admin_required(view):
    """Decorator for protecting Admin-only routes."""
    @wraps(view)
    @login_required
    def wrapped_view(*args, **kwargs):
        if g.user and g.user.role != 'Admin':
            # Unauthorized access attempt
            return jsonify({"status": "error", "message": "Admin permission required"}), 403
        return view(*args, **kwargs)
    return wrapped_view

# --- UTILITY & STATIC ROUTES ---

def serve_file(filename):
    """Serves static files from the root directory."""
    return send_from_directory(ROOT_DIR, filename)

# Static Asset Routes
@app.route('/app.js')
def serve_js(): return serve_file('app.js')
@app.route('/mobile.css')
def serve_mobile_css(): return serve_file('mobile.css')
@app.route('/admin.css')
def serve_admin_css(): return serve_file('admin.css')
@app.route('/assets/<path:filename>')
def serve_assets(filename):
    return send_from_directory(os.path.join(ROOT_DIR, 'assets'), filename)

# --- WEB INTERFACE ROUTES (HTML) ---

@app.route('/login')
def serve_login(): 
    # Check if user is already logged in, redirect to index if so
    if g.user:
        return redirect(url_for('serve_index'))
    return serve_file('login.html')

@app.route('/')
@login_required
def serve_index(): 
    # Coach/Athlete PWA view
    if g.user.role == 'Admin':
        return redirect(url_for('serve_admin_dashboard'))
    return serve_file('index.html') 

@app.route('/admin')
@admin_required
def serve_admin_dashboard(): 
    return serve_file('admin.html')

@app.route('/calendar')
@login_required
def serve_calendar(): 
    return serve_file('calendar.html')

@app.route('/inventory')
@login_required
def serve_inventory(): 
    return serve_file('inventory.html')

@app.route('/users')
@admin_required
def serve_admin_users(): 
    return serve_file('users.html')

@app.route('/ai_dashboard')
@admin_required
def serve_ai_dashboard(): 
    return serve_file('dashboard_ai.html')

# --- API ENDPOINTS (AUTHENTICATION) ---

@app.route('/api/auth/login', methods=['POST'])
def api_login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    user = get_user_by_username(username)

    if user and user.is_active and check_password_hash(user.password_hash, password):
        session.clear()
        session['user_id'] = user.id
        session['user_role'] = user.role
        return jsonify({"status": "success", "user_id": user.id, "role": user.role, "redirect": url_for('serve_index')}), 200
    
    return jsonify({"status": "error", "message": "Invalid username or password"}), 401

@app.route('/api/auth/logout', methods=['POST'])
@login_required
def api_logout():
    session.clear()
    return jsonify({"status": "success", "message": "Logged out", "redirect": url_for('serve_login')}), 200

# --- API ENDPOINTS (ADMIN & CONFIGURATION) ---

@app.route('/api/admin/config', methods=['GET', 'POST'])
@admin_required
def api_admin_config():
    """Handles GET/POST for pricing rules, triggering AI check on change."""
    if request.method == 'GET':
        return jsonify(get_pricing_rules())
        
    if request.method == 'POST':
        update_pricing_rules(request.json)
        # Enqueue task to trigger AI Optimization check after config change
        enqueue_task('ai_optimize_pricing', {})
        return jsonify({"status": "success", "message": "Pricing rules updated and AI optimization triggered."})

# --- API ENDPOINTS (AI & AUTOMATION) ---

@app.route('/api/ai/analyze_video', methods=['POST'])
@login_required
def api_analyze_video():
    """Endpoint for the local video_capture tool to submit a video for AI analysis."""
    data = request.get_json()
    video_url = data.get('video_url') # Expect a URL pointing to the video location
    athlete_id = data.get('athlete_id')

    if not video_url or not athlete_id:
        return jsonify({"status": "error", "message": "Missing required data"}), 400

    # Enqueue the heavy AI processing task
    task_id = enqueue_task('ai_analyze_skill', {
        'video_url': video_url, 
        'athlete_id': athlete_id, 
        'submitted_by': g.user.id
    })
    
    return jsonify({
        "status": "processing", 
        "message": "Video submitted for background AI processing.", 
        "task_id": task_id
    }), 202

@app.route('/api/tasks/status/<task_id>', methods=['GET'])
@login_required
def api_task_status(task_id):
    """Allows front-end to poll the status of background tasks."""
    return jsonify(get_task_status(task_id)), 200

# --- API ENDPOINTS (LOCAL USB TOOL SYNCHRONIZATION) ---

@app.route('/api/tool/sync_session_data', methods=['POST'])
def api_sync_session_data():
    """Receives bulk performance data from the local 'session_log.py' tool."""
    data = request.get_json()
    
    try:
        # NOTE: log_session_metrics is implemented in session_log.py
        logged_count = log_session_metrics(data.get('sessions', [])) 
        
        # Trigger an AI task to recalculate player load after sync
        athlete_ids = list(set([s['athlete_id'] for s in data.get('sessions', [])]))
        if athlete_ids:
            enqueue_task('ai_calculate_load', {'athlete_ids': athlete_ids})

        return jsonify({"status": "success", "synced_count": logged_count}), 200
    except Exception as e:
        app.logger.error(f"Sync failed: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "A critical sync error occurred."}), 500

@app.route('/api/tool/sync_equipment_log', methods=['POST'])
def api_sync_equipment_log():
    """Receives equipment loan/return logs from the local 'equipment_loan.py' tool."""
    data = request.get_json()
    
    try:
        # NOTE: log_equipment_usage is implemented in equipment_loan.py
        logged_count = log_equipment_usage(data.get('logs', []))
        
        # Trigger AI check on stock levels after equipment usage (if applicable)
        enqueue_task('ai_check_inventory', {}) 
        return jsonify({"status": "success", "synced_count": logged_count}), 200
    except Exception as e:
        app.logger.error(f"Equipment sync failed: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Equipment sync failed."}), 500


# --- Application Runner ---
if __name__ == '__main__':
    # Context required for app-dependent operations like db.create_all()
    with app.app_context():
        # IMPORTANT: Call the function from db_connect to create tables and initial data
        from db_connect import init_db_command
        init_db_command() 
        print(f"Database checked and initialized at: {app.config['SQLALCHEMY_DATABASE_URI'].replace('sqlite:///', '')}")
        
        # Queue initial autonomous tasks on startup
        enqueue_task('ai_optimize_pricing', {})
        print("Initial AI optimization task queued.")

    # Run the Flask app
    app.run(host='0.0.0.0', port=5000, debug=os.getenv('FLASK_DEBUG', 'True') == 'True')