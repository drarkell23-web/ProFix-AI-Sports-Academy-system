import os
import json
import uuid
import random
import requests # Simulate sending data over network
from datetime import datetime, timedelta
from flask import current_app
from db_connect import db, EquipmentLoan # Import DB model for writing

# --- CONFIGURATION ---
# Base URL for the main application API (where the tool submits data)
SYNC_API_URL = "http://127.0.0.1:5000/api/tool/sync_equipment_log"

# --- CORE DB WRITING FUNCTION (Used by main_app.py API) ---

def log_equipment_usage(logs: list) -> int:
    """
    Receives a list of equipment loan/return logs from the external tool and
    writes/updates the EquipmentLoan entries in the database.
    
    Args:
        logs: A list of dictionaries, each containing loan/return data.
        
    Returns:
        The total number of logs successfully processed (inserted or updated).
    """
    
    processed_count = 0
    logs_to_add = []
    
    current_app.logger.info(f"Processing {len(logs)} bulk equipment log entries...")
    
    for log in logs:
        equipment_id = log.get('equipment_id')
        athlete_id = log.get('athlete_id')
        log_type = log.get('type') # 'loan' or 'return'
        
        if not equipment_id or not athlete_id or not log_type:
            current_app.logger.warning("Skipping log entry due to missing equipment_id, athlete_id, or type.")
            continue
            
        try:
            timestamp = datetime.strptime(log.get('timestamp'), '%Y-%m-%d %H:%M:%S')
        except (ValueError, TypeError):
            timestamp = datetime.now()

        if log_type == 'loan':
            # Create a new loan entry
            new_loan = EquipmentLoan(
                equipment_id=equipment_id,
                athlete_id=athlete_id,
                loan_time=timestamp,
                return_time=None # Null return_time indicates it is currently loaned out
            )
            logs_to_add.append(new_loan)
            
        elif log_type == 'return':
            # Find the most recent, UNRETURNED loan for this equipment/athlete combination
            unreturned_loan = db.session.execute(
                db.select(EquipmentLoan)
                .filter_by(equipment_id=equipment_id, athlete_id=athlete_id, return_time=None)
                .order_by(EquipmentLoan.loan_time.desc())
            ).scalar_one_or_none()
            
            if unreturned_loan:
                # Update the existing loan record with the return time
                unreturned_loan.return_time = timestamp
                # The ORM handles the update on commit
            else:
                current_app.logger.warning(f"Return log received for EID {equipment_id} but no active loan found.")
                # We still log this as processed, even if it was just a warning
        
        processed_count += 1

    # Bulk insert (new loans) and update (returns) the database
    with db.session.begin():
        if logs_to_add:
            db.session.add_all(logs_to_add)
        # Updates are handled implicitly by modifying the ORM objects (like unreturned_loan)
    
    current_app.logger.info(f"Successfully processed {processed_count} equipment logs.")
    return processed_count

# --- SIMULATED TOOL FUNCTION (Demonstrates how the tool sends the data) ---

def generate_and_sync_mock_data():
    """
    Simulates the external tool generating and sending a payload to the API.
    """
    print("--- Equipment Inventory Tool Simulation ---")
    
    mock_logs = []
    
    # 1. Simulate a new loan
    mock_logs.append({
        'equipment_id': 'CricketHelmet_A45',
        'athlete_id': 1,
        'type': 'loan',
        'timestamp': (datetime.now() - timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S'),
    })
    
    # 2. Simulate a new return
    mock_logs.append({
        'equipment_id': 'HockeyStick_X02',
        'athlete_id': 2,
        'type': 'return',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    })
    
    # 3. Simulate a new loan for a different item
    mock_logs.append({
        'equipment_id': 'WeightedVest_T10',
        'athlete_id': 2,
        'type': 'loan',
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
    })
    
    payload = {'logs': mock_logs}

    # 4. Attempt to Send Data to the API
    try:
        print(f"Attempting to sync {len(mock_logs)} logs to {SYNC_API_URL}...")
        
        # NOTE: This call will only work if main_app.py is running!
        response = requests.post(SYNC_API_URL, json=payload, timeout=5)
        
        if response.status_code == 200:
            result = response.json()
            print(f"SUCCESS: Data synced. Logged {result['synced_count']} equipment logs.")
        else:
            print(f"FAILED: API returned status {response.status_code}. Response: {response.text}")
            
    except requests.exceptions.ConnectionError:
        print(f"ERROR: Could not connect to the ProFix AI server at {SYNC_API_URL}. Is main_app.py running?")
    except Exception as e:
        print(f"An unexpected error occurred during sync: {e}")


# Example of how the tool would run locally (not executed by worker_cli.py)
if __name__ == '__main__':
    generate_and_sync_mock_data()