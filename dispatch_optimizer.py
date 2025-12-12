import os
import json
import uuid
from datetime import datetime, timedelta
import random # Used for simulating skill/load ratings
from flask import current_app
from db_connect import db, Schedule, User, Athlete # User represents Coaches/Resources

# --- CONFIGURATION (Optimization Parameters) ---
# Weights for the decision matrix (Total should sum to 1.0)
DISPATCH_WEIGHTS = {
    'skill_match': 0.45,        # Coach expertise matching request sport/level
    'time_availability': 0.30,  # Schedule fit/minimizing gaps
    'load_balance': 0.15,       # Minimizing burnout/overwork for highly skilled coaches
    'cost_efficiency': 0.10     # Using Tier 1 over Tier 2 if skill is sufficient
}

# --- UTILITY: SIMULATE DATA LOOKUP ---

def get_candidate_resources(request_details: dict) -> list:
    """
    Simulates fetching a list of available coaches and resources within the timeframe,
    and retrieving their simulated skill/load ratings.
    """
    start_time = datetime.strptime(request_details['start_time'], '%Y-%m-%d %H:%M')
    end_time = datetime.strptime(request_details['end_time'], '%Y-%m-%d %H:%M')
    requested_sport = request_details['sport']

    # 1. Find all available Coaches (Users with role 'Coach')
    # In a real system, this checks the Schedule table for conflicts
    available_coaches = db.session.execute(
        db.select(User).filter_by(role='Coach')
    ).scalars().all()

    candidates = []
    
    for coach in available_coaches:
        # Simulate availability check (check for conflicts in the Schedule table)
        is_booked = db.session.execute(
            db.select(Schedule)
            .filter(Schedule.resource_id == coach.id)
            .filter(Schedule.resource_type == 'Coach')
            .filter(Schedule.end_time > start_time)
            .filter(Schedule.start_time < end_time)
        ).first()

        if is_booked:
            continue

        # Simulate Skill Rating (0.0 to 1.0)
        skill_match = random.uniform(0.6, 0.99) if coach.full_name == 'Coach Alice' else random.uniform(0.1, 0.7)
        
        # Simulate Current Load (0.0 = low, 1.0 = burnout risk)
        load_balance = random.uniform(0.0, 0.8)

        candidates.append({
            'id': coach.id,
            'name': coach.full_name,
            'skill_match': skill_match,
            'load_balance': load_balance,
            'resource_type': 'Coach',
            'cost_tier': 1 if skill_match > 0.8 else 2 # Assume high skill is Tier 1
        })
        
    # 2. Add available facilities (Simulate availability for the requested sport)
    # This process would also check the Schedule table for conflicts
    if requested_sport == 'Cricket':
        candidates.append({'id': 101, 'name': 'Cricket Pitch A', 'resource_type': 'Pitch', 'skill_match': 1.0, 'load_balance': 0.5, 'cost_tier': 1})
        candidates.append({'id': 102, 'name': 'Batting Cage 1', 'resource_type': 'Cage', 'skill_match': 1.0, 'load_balance': 0.5, 'cost_tier': 2})
    elif requested_sport == 'Hockey':
        candidates.append({'id': 201, 'name': 'Hockey Rink West', 'resource_type': 'Rink', 'skill_match': 1.0, 'load_balance': 0.5, 'cost_tier': 1})
        
    return candidates

# --- CORE AI FUNCTION ---

def optimize_schedule(job_id: str, request_details: dict) -> dict:
    """
    Uses a multi-criteria decision matrix to find the optimal assignment 
    (Coach + Resource) for a new job.
    
    Args:
        job_id: A unique ID for the job being scheduled.
        request_details: Contains 'athlete_id', 'sport', 'start_time', 'end_time', etc.
        
    Returns:
        A dictionary with the assigned coach/resource and confirmation details.
    """
    current_app.logger.info(f"Starting dispatch optimization for job {job_id[:8]}.")
    
    candidate_list = get_candidate_resources(request_details)
    
    if not candidate_list:
        return {"status": "failed", "message": "No available coaches or resources found for the requested time/sport."}
        
    best_coach_score = -999.0
    best_resource_score = -999.0
    
    best_coach = None
    best_resource = None

    # --- 1. Evaluate Coaches ---
    coach_candidates = [c for c in candidate_list if c['resource_type'] == 'Coach']
    
    for coach in coach_candidates:
        # Cost Efficiency: Tier 2 (cheaper) is better (score closer to 1.0)
        cost_score = 1.0 if coach['cost_tier'] == 2 else 0.5
        
        # Skill Match: Direct score
        skill_score = coach['skill_match']
        
        # Load Balance: Inverse of load (0.0 load is best = 1.0 score)
        load_score = 1.0 - coach['load_balance']
        
        # Time Availability: (Simulated perfect time fit: score 1.0)
        time_score = 1.0
        
        # Calculate Weighted Score (Optimization Goal: Maximize Score)
        composite_score = (
            skill_score * DISPATCH_WEIGHTS['skill_match'] +
            time_score * DISPATCH_WEIGHTS['time_availability'] +
            load_score * DISPATCH_WEIGHTS['load_balance'] +
            cost_score * DISPATCH_WEIGHTS['cost_efficiency']
        )
        
        if composite_score > best_coach_score:
            best_coach_score = composite_score
            best_coach = coach
    
    # --- 2. Evaluate Facilities/Resources ---
    # Simplified: Find the highest priority resource (e.g., Pitch over Cage) that is available.
    resource_candidates = [r for r in candidate_list if r['resource_type'] != 'Coach']
    if resource_candidates:
        # Simple selection: prioritize Pitch/Rink (Tier 1) over Cage (Tier 2)
        best_resource = sorted(resource_candidates, key=lambda x: x['cost_tier'])[0]

    if not best_coach:
        return {"status": "failed", "message": "Optimization failed to assign a qualified coach."}

    # --- 3. Final Assignment and DB COMMIT ---
    start_time_dt = datetime.strptime(request_details['start_time'], '%Y-%m-%d %H:%M')
    end_time_dt = datetime.strptime(request_details['end_time'], '%Y-%m-%d %H:%M')
    
    # Commit Coach Assignment
    coach_schedule = Schedule(
        title=f"Job {job_id[:8]}: {request_details['sport']} Session (Coach)",
        resource_type='Coach',
        resource_id=best_coach['id'],
        start_time=start_time_dt,
        end_time=end_time_dt,
        ai_assigned=True
    )
    db.session.add(coach_schedule)
    
    # Commit Facility Assignment (if one was selected)
    if best_resource:
        resource_schedule = Schedule(
            title=f"Job {job_id[:8]}: {request_details['sport']} Session ({best_resource['resource_type']})",
            resource_type=best_resource['resource_type'],
            resource_id=best_resource['id'],
            start_time=start_time_dt,
            end_time=end_time_dt,
            ai_assigned=True
        )
        db.session.add(resource_schedule)

    db.session.commit()
    current_app.logger.info(f"Job {job_id[:8]} assigned to Coach {best_coach['name']} and {best_resource['name'] if best_resource else 'N/A'}.")

    return {
        "status": "success",
        "assigned_coach": best_coach['name'],
        "coach_id": best_coach['id'],
        "assigned_resource": best_resource['name'] if best_resource else None,
        "assigned_time": start_time_dt.isoformat(),
        "optimization_score": round(best_coach_score, 4)
    }