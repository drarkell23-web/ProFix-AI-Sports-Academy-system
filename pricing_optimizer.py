import os
import json
import numpy as np
from datetime import datetime, timedelta
from flask import current_app
from db_connect import db, Schedule, Configuration, get_pricing_rules, update_pricing_rules

# --- CONFIGURATION CONSTANTS (Derived from DB config) ---
# These are loaded dynamically in the main function.

# --- UTILITY: GET REAL-TIME DATA ---

def get_current_capacity_metrics(config: dict) -> dict:
    """
    Calculates the current and future occupancy/demand metrics based on the Schedule table.
    
    Returns:
        A dictionary containing key metrics like 'cricket_occupancy', 'hockey_occupancy', 'demand_index'.
    """
    now = datetime.now()
    
    # 1. Calculate Current Occupancy (Scheduled vs Total Slots)
    
    # Simulate total available slots for the next 7 days for two main resources
    DAYS_FORWARD = 7
    TOTAL_CRICKET_SLOTS = 7 * 10 * 4 # 7 days * 10 hours peak * 4 pitches/cages
    TOTAL_HOCKEY_SLOTS = 7 * 10 * 2  # 7 days * 10 hours peak * 2 rinks
    
    # Count booked sessions in the next 7 days
    future_schedules = db.session.execute(
        db.select(Schedule)
        .filter(Schedule.start_time >= now)
        .filter(Schedule.start_time <= now + timedelta(days=DAYS_FORWARD))
    ).scalars().all()
    
    cricket_bookings = sum(1 for s in future_schedules if 'cricket' in s.resource_type.lower() or 'pitch' in s.resource_type.lower())
    hockey_bookings = sum(1 for s in future_schedules if 'hockey' in s.resource_type.lower() or 'rink' in s.resource_type.lower())
    
    cricket_occupancy = cricket_bookings / TOTAL_CRICKET_SLOTS if TOTAL_CRICKET_SLOTS > 0 else 0
    hockey_occupancy = hockey_bookings / TOTAL_HOCKEY_SLOTS if TOTAL_HOCKEY_SLOTS > 0 else 0
    
    # 2. Calculate Demand Index (Based on recent booking velocity - simulate)
    RECENT_BOOKINGS_WINDOW_HOURS = 48
    recent_bookings_count = db.session.execute(
        db.select(Schedule)
        .filter(Schedule.start_time >= now - timedelta(hours=RECENT_BOOKINGS_WINDOW_HOURS))
    ).count()
    
    # Normalize demand index (e.g., 50 recent bookings = high demand)
    DEMAND_MAX = 50
    demand_index = min(1.0, recent_bookings_count / DEMAND_MAX) 

    return {
        "cricket_occupancy": round(cricket_occupancy, 3), # 0.0 to 1.0
        "hockey_occupancy": round(hockey_occupancy, 3),
        "demand_index": round(demand_index, 3) # 0.0 to 1.0
    }

# --- CORE AI FUNCTION ---

def run_dynamic_pricing() -> dict:
    """
    Executes the dynamic pricing optimization algorithm.
    """
    current_app.logger.info("Starting Dynamic Pricing Optimization...")
    
    # 1. Fetch Configuration and Status
    config = get_pricing_rules()
    if not config.get('dynamic_pricing_enabled', False):
        current_app.logger.warning("Dynamic pricing is disabled in config. Optimization skipped.")
        return {"status": "skipped", "changes_applied": 0}
        
    metrics = get_current_capacity_metrics(config)
    changes_made = 0
    new_config_updates = {}
    
    # Extract AI control parameters
    SENSITIVITY = config.get('ai_pricing_sensitivity_factor', 0.05)
    MAX_INCREASE = config.get('ai_pricing_max_increase_percent', 25) / 100.0
    MAX_DECREASE = config.get('ai_pricing_max_decrease_percent', 10) / 100.0
    HIGH_DEMAND_THRESHOLD = config.get('dynamic_modifier_high_demand_threshold', 85) / 100.0

    # 2. Define Target Resources and Base Rates (must match keys in config)
    TARGET_RESOURCES = {
        'resource_base_rate_cricket_pitch_per_hour': metrics['cricket_occupancy'],
        'resource_base_rate_hockey_rink_per_hour': metrics['hockey_occupancy'],
        'private_session_coach_tier_1_rate': metrics['demand_index'], # Adjust based on general demand
        'private_session_coach_tier_2_rate': metrics['demand_index']
    }

    # 3. Apply the Optimization Model
    for config_key, current_occupancy in TARGET_RESOURCES.items():
        base_rate = config.get(config_key)
        if base_rate is None:
            continue
            
        # Determine the target occupancy/demand metric to use for adjustment
        metric_to_use = current_occupancy

        # A. Calculate Base Adjustment Factor
        # If occupancy is 70% (0.7) and threshold is 85% (0.85): metric_to_use - THRESHOLD is negative, price drops.
        # If occupancy is 90% (0.9) and threshold is 85% (0.85): metric_to_use - THRESHOLD is positive, price rises.
        
        # Deviation from ideal threshold (ideal is slightly below high demand for stable revenue)
        deviation = metric_to_use - HIGH_DEMAND_THRESHOLD
        
        # Adjustment factor: Deviation * Sensitivity (e.g., 0.05 deviation * 0.05 sensitivity = 0.0025)
        adjustment_factor = deviation * SENSITIVITY * 10 
        
        # B. Cap the Adjustment based on MAX limits
        if adjustment_factor > 0:
            # Cap increase at MAX_INCREASE
            adjustment_factor = min(adjustment_factor, MAX_INCREASE)
        elif adjustment_factor < 0:
            # Cap decrease at MAX_DECREASE
            adjustment_factor = max(adjustment_factor, -MAX_DECREASE) 
        
        # C. Calculate New Rate
        new_rate = base_rate * (1 + adjustment_factor)
        
        # Round to nearest 0.50 for clean pricing display
        new_rate = round(new_rate * 2) / 2
        
        # D. Check if change is significant enough to apply
        if abs(new_rate - base_rate) >= 0.50:
            new_config_updates[config_key] = new_rate
            changes_made += 1
            current_app.logger.info(f"Price Change: {config_key} moved from ${base_rate:.2f} to ${new_rate:.2f} (Dev: {deviation:.2f})")
            
    # 4. Apply Changes to the Database
    if changes_made > 0:
        update_pricing_rules(new_config_updates) # This updates the Configuration table
        current_app.logger.info(f"Dynamic pricing finalized. {changes_made} updates committed.")
        
    return {"status": "completed", "changes_applied": changes_made, "new_rates": new_config_updates}