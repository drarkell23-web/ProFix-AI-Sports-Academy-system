import os
import uuid
import json
import datetime
from flask import current_app
from db_connect import db # Import the SQLAlchemy object

# --- DB MODEL FOR THE TASK QUEUE ---

class Task(db.Model):
    """Represents an asynchronous task to be processed by worker_cli.py."""
    __tablename__ = 'tasks'
    
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    task_type = db.Column(db.String(100), nullable=False) # e.g., 'ai_analyze_skill', 'generate_report'
    payload = db.Column(db.Text, nullable=False) # JSON string of task parameters
    status = db.Column(db.String(20), default='PENDING', nullable=False) # PENDING, RUNNING, COMPLETED, FAILED
    queued_at = db.Column(db.DateTime, default=db.func.current_timestamp())
    started_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    message = db.Column(db.Text) # Stores success message or error details

    def to_dict(self):
        """Converts the Task object to a dictionary for worker processing."""
        return {
            "id": self.id,
            "task_type": self.task_type,
            "payload": json.loads(self.payload),
            "status": self.status,
            "queued_at": self.queued_at.isoformat() if self.queued_at else None
        }

# --- CORE QUEUE MANAGEMENT FUNCTIONS ---

def enqueue_task(task_type: str, payload: dict) -> str:
    """
    Adds a new task to the queue. Called by main_app.py APIs.
    
    Args:
        task_type: The name of the function to execute (e.g., 'ai_optimize_pricing').
        payload: Dictionary of arguments required by the task function.
    
    Returns:
        The UUID of the newly created task.
    """
    with current_app.app_context():
        new_task = Task(
            task_type=task_type,
            payload=json.dumps(payload),
            status='PENDING'
        )
        db.session.add(new_task)
        db.session.commit()
        
        current_app.logger.info(f"[QUEUE] Task {new_task.id[:8]} enqueued: {task_type}")
        return new_task.id

def get_pending_tasks(limit: int = 10) -> list:
    """
    Retrieves the oldest PENDING tasks from the queue. Called by worker_cli.py.
    
    Args:
        limit: The maximum number of tasks to retrieve.
        
    Returns:
        A list of dictionaries representing the tasks.
    """
    # NOTE: This function is expected to be called within the worker_cli.py's app_context
    tasks = db.session.execute(
        db.select(Task)
        .filter_by(status='PENDING')
        .order_by(Task.queued_at.asc()) # FIFO (First-In, First-Out)
        .limit(limit)
    ).scalars().all()
    
    # Immediately mark these tasks as running, or another worker might pick them up.
    # We will let the 'worker_cli.py' handle status updates to ensure consistency.
    
    return [task.to_dict() for task in tasks]

def update_task_status(task_id: str, new_status: str, message: str = None) -> bool:
    """
    Updates the status and completion/failure details of a task.
    
    Args:
        task_id: The ID of the task to update.
        new_status: The new status ('RUNNING', 'COMPLETED', 'FAILED').
        message: Optional message (success log or error traceback).
        
    Returns:
        True if the update was successful.
    """
    # NOTE: This function is expected to be called within the worker_cli.py's app_context
    task = db.session.get(Task, task_id)
    if not task:
        return False
        
    task.status = new_status
    task.message = message
    
    if new_status == 'RUNNING' and not task.started_at:
        task.started_at = datetime.datetime.now()
    elif new_status in ('COMPLETED', 'FAILED'):
        task.completed_at = datetime.datetime.now()
        
    db.session.commit()
    return True

def get_task_status(task_id: str) -> dict:
    """
    Retrieves the status of a specific task. Used by front-end polling APIs (main_app.py).
    """
    with current_app.app_context():
        task = db.session.get(Task, task_id)
        if not task:
            return {"status": "error", "message": "Task not found"}
            
        # Format for front-end consumption
        return {
            "status": task.status, 
            "message": task.message, 
            "task_type": task.task_type,
            "queued_at": task.queued_at.isoformat() if task.queued_at else None
        }