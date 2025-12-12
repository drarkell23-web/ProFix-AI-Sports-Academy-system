import os
import json
import uuid
import random
import requests # Simulate sending data over network
from datetime import datetime
from flask import current_app
from db_connect import db, PerformanceMetric, Athlete # Import DB models for writing

# --- CONFIGURATION ---
# Base URL for the main application API (where the tool submits data)
SYNC_API_URL = "http://127.0.0.1:5000/api/tool/sync_session_data"

# --- CORE DB WRITING FUNCTION (Used by main_app.py API) ---

def log_session_metrics(sessions: list) -> int:
    """
    Receives a list of session data dictionaries from the external tool and
    writes them as individual PerformanceMetric entries to the database.
    
    Args:
        sessions: A list of dictionaries, each containing metric data.
        
    Returns:
        The total number of metrics successfully logged.
    """
    
    logged_count = 0
    metrics_to_add = []
    
    current_app.logger.info(f"Processing {len(sessions)} bulk session entries...")
    
    for session in sessions:
        athlete_id = session.get('athlete_id')
        session_id = session.get('session_id')
        metrics = session.get('metrics', []) # List of {"name": str, "value": float}
        
        if not athlete_id or not session_id:
            current_app.logger.warning("Skipping session entry due to missing athlete_id or session_id.")
            continue
            
        for metric in metrics:
            try:
                # Ensure the recorded date is parsed correctly, default to now if missing
                date_recorded = datetime.strptime(session.get('timestamp'), '%Y-%m-%d %H:%M:%S')
            except (ValueError, TypeError):
                date_recorded = datetime.now()
                
            new_metric = PerformanceMetric(
                athlete_id=athlete_id,
                metric_name=metric['name'],
                value=metric['value'],
                date_recorded=date_recorded,
                session_id=session_id
            )
            metrics_to_add.append(new_metric)
            logged_count += 1

    # Bulk insert into the database
    with db.session.begin():
        db.session.add_all(metrics_to_add)
    # The transaction commit is handled by the 'with' block

    current_app.logger.info(f"Successfully logged {logged_count} new performance metrics.")
    return logged_count

# --- SIMULATED TOOL FUNCTION (Demonstrates how the tool sends the data) ---

def generate_and_sync_mock_data():
    """
    Simulates the external tool generating and sending a payload to the API.
    """
    print("--- Performance Tool Simulation ---")
    
    # 1. Generate Mock Data (e.g., for two different athletes)
    mock_sessions = []
    athlete_ids_to_sync = [1, 2] # Use the two athletes created in db_connect.py
    
    for aid in athlete_ids_to_sync:
        session_uuid = str(uuid.uuid4())
        
        # Simulate different metric types for each session
        session_metrics = [
            {'name': 'TrainingLoadScore', 'value': random.uniform(0.5, 3.0)},
            {'name': 'MaxPowerOutput', 'value': random.uniform(1.0, 2.5)},
            {'name': 'ShotCount', 'value': random.randint(50, 200)},
        ]
        
        mock_sessions.append({
            'athlete_id': aid,
            'session_id': session_uuid,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'metrics': session_metrics
        })
    
    payload = {'sessions': mock_sessions}

    # 2. Attempt to Send Data to the API
    try:
        print(f"Attempting to sync {len(mock_sessions)} sessions to {SYNC_API_URL}...")
        
        # NOTE: This call will only work if main_app.py is running!
        response = requests.post(SYNC_API_URL, json=payload, timeout=5)
        
        if response.status_code == 200:
            result = response.json()
            print(f"SUCCESS: Data synced. Logged {result['synced_count']} metrics.")
        else:
            print(f"FAILED: API returned status {response.status_code}. Response: {response.text}")
            
    except requests.exceptions.ConnectionError:
        print(f"ERROR: Could not connect to the ProFix AI server at {SYNC_API_URL}. Is main_app.py running?")
    except Exception as e:
        print(f"An unexpected error occurred during sync: {e}")


# Example of how the tool would run locally (not executed by worker_cli.py)
if __name__ == '__main__':
    generate_and_sync_mock_data()