import time
from datetime import datetime, timedelta
from flask import current_app
from queue_service import enqueue_task
from reporting_engine import generate_predictive_report
from pricing_optimizer import run_dynamic_pricing

# --- CONFIGURATION (Optimization schedules from the DB config) ---
# This dictionary represents the scheduled jobs stored in a Configuration table

SCHEDULED_JOBS = {
    # Job 1: Daily Pricing Optimization (Financial Impact)
    "pricing_optimization": {
        "interval_minutes": 1440, # Daily
        "last_run": None,
        "next_run": datetime.now() + timedelta(minutes=10),
        "target_function": run_dynamic_pricing,
        "description": "Runs the AI Dynamic Pricing Optimizer."
    },
    # Job 2: Weekly Predictive Reporting (Admin Oversight)
    "predictive_reporting": {
        "interval_minutes": 10080, # Weekly
        "last_run": None,
        "next_run": datetime.now() + timedelta(days=7),
        "target_function": generate_predictive_report,
        "description": "Generates the high-level predictive report (PDF and Email)."
    },
    # Job 3: Hourly Athlete Risk Recalculation (Operational)
    "risk_recalculation": {
        "interval_minutes": 60, # Hourly
        "last_run": None,
        "next_run": datetime.now() + timedelta(hours=1),
        "target_function": lambda: enqueue_task('recalculate_all_risk_scores'),
        "description": "Recalculates Injury Risk Score for all active athletes."
    }
}

# --- CORE SCHEDULING ENGINE ---

def check_and_run_scheduled_tasks(force_run_all: bool = False) -> list:
    """
    Checks all defined scheduled jobs and executes those past their 'next_run' time.
    Executed by the worker_cli.py loop.
    
    Returns:
        A list of task names that were executed.
    """
    executed_tasks = []
    now = datetime.now()
    
    current_app.logger.info("Scheduler: Checking for pending timed tasks...")
    
    for job_name, job_details in SCHEDULED_JOBS.items():
        if force_run_all or now >= job_details['next_run']:
            current_app.logger.info(f"Scheduler: Executing scheduled job: {job_name}")
            
            try:
                # 1. Execute the target function
                # For simplicity, we run optimization/reporting functions synchronously in the worker.
                # For long tasks, this would call enqueue_task()
                result = job_details['target_function']() 
                
                # 2. Update schedule details
                job_details['last_run'] = now
                
                # Calculate the next run time
                interval = job_details['interval_minutes']
                job_details['next_run'] = now + timedelta(minutes=interval)
                
                executed_tasks.append(job_name)
                current_app.logger.info(f"Scheduler: Job {job_name} complete. Next run at: {job_details['next_run'].strftime('%H:%M')}")
                
            except Exception as e:
                current_app.logger.error(f"Scheduler: Job {job_name} FAILED: {e}")
                
    if not executed_tasks:
        current_app.logger.info("Scheduler: No tasks ready to run.")
        
    return executed_tasks