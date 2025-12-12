import time
import os
import sys
import datetime
from dotenv import load_dotenv

# We need a minimal Flask app instance to establish application context for DB access
from flask import Flask, current_app

# --- Core Service Imports ---
from db_connect import db 
from queue_service import get_pending_tasks, update_task_status
from ai_agent import route_task_to_ai # This handles calling the specialized AI modules
from reporting_engine import generate_predictive_report

# --- CONFIGURATION ---
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(ROOT_DIR, 'settings.env'))

# Create a minimal Flask app instance just for configuration and context
app = Flask(__name__)
# Use SQLite DB Path defined in main_app configuration logic
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(ROOT_DIR, 'profix_saas.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Load worker-specific configurations
app.config['REPORTING_CYCLE_SECONDS'] = int(os.getenv('WORKER_AUTONOMY_CYCLE_SECONDS', 3600)) # Default: 1 hour

db.init_app(app)

# --- WORKER EXECUTION LOGIC ---

def execute_task(task: dict):
    """
    Executes a single task by routing it through the central AI agent or utility functions.
    """
    task_id = task.get('id')
    task_type = task.get('task_type')
    payload = task.get('payload', {})
    
    print(f"|--- Processing Task {task_id[:8]} ({task_type})")
    
    try:
        # 1. Update status immediately to RUNNING
        update_task_status(task_id, 'RUNNING', f"Starting execution at {datetime.datetime.now()}") 

        # 2. Route the task based on type
        if task_type.startswith('ai_'):
            # All complex AI tasks go through the central router
            result = route_task_to_ai(task_type, payload)
            
            if result.get('status') == 'success':
                message = result.get('message', "AI task completed successfully.")
                update_task_status(task_id, 'COMPLETED', message)
            else:
                # Handle failure reported by the AI Agent
                message = result.get('message', "AI task reported non-critical failure.")
                update_task_status(task_id, 'FAILED', message)
                
        # 3. Handle non-AI Utility Tasks (e.g., Report Generation, Email)
        elif task_type == 'generate_report':
            # NOTE: These utilities will be implemented later, assuming they exist now
            from pdf_service import generate_report_pdf
            from email_service import send_email_notification

            file_path = generate_report_pdf(payload.get('type', 'Performance'), payload.get('params', {}))
            
            # Send the generated PDF report to the admin email
            send_email_notification(
                to_email=os.getenv('ADMIN_EMAIL'),
                subject=f"Requested Report: {payload.get('type', 'Performance')} Generated",
                body="The requested report is attached for your review.",
                attachment_path=file_path
            )
            message = f"Report {payload.get('type')} generated and emailed successfully."
            update_task_status(task_id, 'COMPLETED', message)

        else:
            # Task not recognized
            message = f"Unknown task type received: {task_type}"
            update_task_status(task_id, 'FAILED', message)
            return

        print(f"|--- Task {task_id[:8]} COMPLETED: {message}")

    except Exception as e:
        error_msg = f"CRITICAL WORKER ERROR in {task_type}: {e.__class__.__name__} - {str(e)}"
        print(f"|--- Task {task_id[:8]} FAILED: {error_msg}", file=sys.stderr)
        # Store detailed error in the message field
        update_task_status(task_id, 'FAILED', error_msg)


def run_worker_loop():
    """
    The main loop for the worker process, continuously checking the queue and running scheduled autonomous tasks.
    """
    print(f"--- ProFix AI Worker CLI Started (PID: {os.getpid()}) ---")
    print(f"Autonomous cycle set to {current_app.config['REPORTING_CYCLE_SECONDS']} seconds.")

    last_report_time = time.time()
    
    # Run loop indefinitely
    while True:
        # 1. PROCESS QUEUED TASKS (tasks requested by main_app.py)
        tasks = get_pending_tasks(limit=10) # Process tasks in batches
        
        if tasks:
            print(f"\n[QUEUE] Found {len(tasks)} PENDING tasks to process.")
            for task in tasks:
                execute_task(task)
        else:
            # Idle behavior: print a dot to show the worker is alive
            sys.stdout.write('.') 
            sys.stdout.flush()
        
        # 2. RUN AUTONOMOUS SCHEDULER (Scheduled AI Tasks)
        current_time = time.time()
        reporting_interval = current_app.config['REPORTING_CYCLE_SECONDS']
        
        if (current_time - last_report_time) > reporting_interval:
            print(f"\n[AUTONOMY] Triggering scheduled tasks...")
            
            # Task A: Run the Predictive Financial/Resource Reports
            # generate_predictive_report() is implemented in reporting_engine.py
            report_result = generate_predictive_report() 
            print(f"[AUTONOMY] Reports generated. Next Revenue Prediction: ${report_result.get('revenue_prediction', 'N/A')}")
            
            # Task B: Trigger the continuous pricing optimizer check
            # This task is enqueued for worker processing to handle DB transactions cleanly
            from queue_service import enqueue_task
            enqueue_task('ai_optimize_pricing', {'reason': 'scheduled_cycle'})
            
            last_report_time = current_time
            print("[AUTONOMY] Scheduled tasks complete. Resuming queue monitor.")

        # 3. PAUSE/SLEEP
        time.sleep(2) # Wait 2 seconds before checking the queue again


if __name__ == '__main__':
    # Flask application context is necessary for db interaction outside of a request
    with app.app_context():
        try:
            # Verify DB connection before starting the endless loop
            db.session.execute(db.select(1)).one() 
            print("Database connection verified.")
            
            # Start the main worker loop
            run_worker_loop()
        except Exception as e:
            print(f"CRITICAL STARTUP FAILURE: Could not connect to the database or start worker. Error: {e}", file=sys.stderr)
            sys.exit(1)