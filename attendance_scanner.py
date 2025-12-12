import os
import json
from datetime import datetime
from flask import current_app
from db_connect import db, AttendanceLog # Assume a new DB model: AttendanceLog

# --- CONFIGURATION ---
SYNC_API_URL_ATTENDANCE = "http://127.0.0.1:5000/api/tool/sync_attendance_log"

# --- CORE DB WRITING FUNCTION (Used by main_app.py API) ---

def log_attendance_event(events: list) -> int:
    """
    Receives a list of attendance events (check-in/check-out) and logs them.
    
    Args:
        events: A list of dictionaries, each containing event data.
        
    Returns:
        The total number of attendance records processed.
    """
    
    logged_count = 0
    logs_to_add = []
    
    current_app.logger.info(f"Processing {len(events)} bulk attendance entries...")
    
    for event in events:
        athlete_id = event.get('athlete_id')
        event_type = event.get('type') # 'check_in' or 'check_out'
        
        if not athlete_id or not event_type:
            current_app.logger.warning("Skipping attendance entry due to missing ID or type.")
            continue
            
        try:
            timestamp = datetime.strptime(event.get('timestamp'), '%Y-%m-%d %H:%M:%S')
        except (ValueError, TypeError):
            timestamp = datetime.now()
            
        # 1. Check for Existing Open Session
        if event_type == 'check_out':
            # Try to find the most recent open session for this athlete
            open_session = db.session.execute(
                db.select(AttendanceLog)
                .filter_by(athlete_id=athlete_id, check_out_time=None)
                .order_by(AttendanceLog.check_in_time.desc())
            ).scalar_one_or_none()
            
            if open_session:
                open_session.check_out_time = timestamp
                current_app.logger.info(f"Closed session for A{athlete_id}. Duration: {timestamp - open_session.check_in_time}")
                logged_count += 1
                continue # Skip to next event
            else:
                current_app.logger.warning(f"Check-out received for A{athlete_id} but no matching check-in found.")
                
        
        # 2. Log New Check-in
        if event_type == 'check_in':
            new_log = AttendanceLog(
                athlete_id=athlete_id,
                check_in_time=timestamp,
                check_out_time=None,
                # Additional fields: e.g., location=event.get('location')
            )
            logs_to_add.append(new_log)
            logged_count += 1

    # Bulk insert new check-ins
    with db.session.begin():
        db.session.add_all(logs_to_add)
    
    current_app.logger.info(f"Successfully processed {logged_count} attendance events.")
    return logged_count