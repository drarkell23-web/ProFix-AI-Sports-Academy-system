import os
import uuid
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from flask import current_app
from db_connect import db, Athlete, PerformanceMetric, InjuryLog
from auth_service import get_user_by_id # Used to simulate fetching coach communication sentiment (future link)

# --- CONFIGURATION & MODEL PARAMETERS ---

# ACWR window: Acute is last 7 days, Chronic is last 28 days
ACUTE_WINDOW_DAYS = 7
CHRONIC_WINDOW_DAYS = 28

# Weights for the composite risk score (total should sum to 1.0)
RISK_WEIGHTS = {
    'acwr_ratio': 0.50,         # Training load imbalance is the biggest factor
    'metric_drop': 0.30,        # Performance drop suggests fatigue/overtraining
    'injury_history_severity': 0.10, # Past injuries increase re-injury risk
    'sentiment_signal': 0.10     # Athlete/parent communication suggests stress/discomfort
}

# Thresholds
ACWR_HIGH_RISK_THRESHOLD = 1.5 # ACWR > 1.5 is often considered high risk
PERFORMANCE_DROP_THRESHOLD = 0.15 # 15% drop in key metric

# --- CORE AI FUNCTION ---

def calculate_injury_risk(athlete_id: int) -> float:
    """
    Calculates a composite injury risk score for a single athlete based on
    training load, performance, and history.
    
    Args:
        athlete_id: The ID of the athlete to analyze.
        
    Returns:
        The composite risk score (float), where higher is riskier.
    """
    current_app.logger.info(f"Starting injury risk calculation for Athlete {athlete_id}.")

    athlete = db.session.get(Athlete, athlete_id)
    if not athlete:
        current_app.logger.error(f"Athlete ID {athlete_id} not found for risk calculation.")
        return 0.0

    today = datetime.now()
    risk_components = {}
    
    # --- 1. ACUTE:CHRONIC WORKLOAD RATIO (ACWR) Calculation ---
    
    # Simulate fetching a quantitative 'TrainingLoadScore' metric from the DB
    # In a real system, this score comes from session_log.py metric uploads.
    end_date = today.strftime('%Y-%m-%d')
    
    # Simulating a more complex query for a specific metric over time
    metrics = db.session.execute(
        db.select(PerformanceMetric.value, PerformanceMetric.date_recorded)
        .filter(PerformanceMetric.athlete_id == athlete_id)
        .filter(PerformanceMetric.metric_name == 'TrainingLoadScore')
        .order_by(PerformanceMetric.date_recorded.desc())
        .limit(CHRONIC_WINDOW_DAYS) # Only need the last 28 days of data points
    ).all()

    if len(metrics) < ACUTE_WINDOW_DAYS:
        # Not enough data for a reliable calculation
        risk_components['acwr_ratio'] = 0.0
        current_app.logger.warning(f"Athlete {athlete_id} lacks sufficient load data.")
    else:
        metric_df = pd.DataFrame(metrics, columns=['value', 'date_recorded'])
        
        # Calculate Acute Load (last 7 days average)
        acute_start = today - timedelta(days=ACUTE_WINDOW_DAYS)
        acute_load = metric_df[metric_df['date_recorded'] >= acute_start]['value'].mean()
        
        # Calculate Chronic Load (last 28 days average)
        chronic_start = today - timedelta(days=CHRONIC_WINDOW_DAYS)
        chronic_load = metric_df[metric_df['date_recorded'] >= chronic_start]['value'].mean()
        
        # Calculate ACWR
        acwr = acute_load / chronic_load if chronic_load and chronic_load > 0 else 0.0
        
        # Normalize ACWR risk: Base risk is 0 if ACWR <= 1.0. Ramps up steeply after 1.5.
        acwr_risk = max(0.0, (acwr - 1.0) * 0.5) 
        risk_components['acwr_ratio'] = min(1.0, acwr_risk) # Cap risk at 1.0 (100%)
        current_app.logger.info(f"Athlete {athlete_id} ACWR: {acwr:.2f}, Risk Component: {risk_components['acwr_ratio']:.2f}")

    # --- 2. Performance Drop Signal ---
    
    # Identify a key performance metric (e.g., jump height, 10m sprint time)
    KEY_METRIC = 'MaxPowerOutput'
    
    recent_metrics = db.session.execute(
        db.select(PerformanceMetric.value)
        .filter(PerformanceMetric.athlete_id == athlete_id)
        .filter(PerformanceMetric.metric_name == KEY_METRIC)
        .order_by(PerformanceMetric.date_recorded.desc())
        .limit(10) # Look at the last 10 data points
    ).scalars().all()

    if len(recent_metrics) >= 5:
        latest_value = recent_metrics[0]
        recent_average = np.mean(recent_metrics[1:5])
        
        if recent_average > 0:
            # Calculate the drop percentage (e.g., 1.0 - (latest/average))
            drop_percent = 1.0 - (latest_value / recent_average)
            
            # Normalize risk based on threshold (e.g., 15% drop is high risk)
            drop_risk = max(0.0, (drop_percent / PERFORMANCE_DROP_THRESHOLD)) 
            risk_components['metric_drop'] = min(0.4, drop_risk) # Cap contribution
            current_app.logger.info(f"Athlete {athlete_id} Drop %: {drop_percent:.2f}. Risk: {risk_components['metric_drop']:.2f}")
        else:
            risk_components['metric_drop'] = 0.0
    else:
        risk_components['metric_drop'] = 0.0 # Insufficient data

    # --- 3. Injury History Severity ---
    
    # Calculate the average severity of past injuries (Severity 1-5 scale)
    history_severity = db.session.execute(
        db.select(db.func.avg(InjuryLog.severity))
        .filter(InjuryLog.athlete_id == athlete_id)
    ).scalar() or 0.0
    
    # Normalize risk: Severity score 3/5 gives 0.6 risk contribution
    risk_components['injury_history_severity'] = history_severity / 5.0

    # --- 4. Sentiment Signal (Simulated) ---
    # This simulates a lookup to the sentiment_analyzer database/cache
    # A low sentiment score (closer to 0) means high stress/negative feelings -> higher risk
    simulated_sentiment_score = np.random.uniform(0.1, 0.9) 
    
    # Risk is inverse of sentiment (1.0 - sentiment score). Cap at 0.5 for stability.
    sentiment_risk = 1.0 - simulated_sentiment_score
    risk_components['sentiment_signal'] = min(0.5, sentiment_risk)
    
    # --- 5. COMPUTE FINAL COMPOSITE RISK SCORE ---
    
    final_risk_score = (
        risk_components.get('acwr_ratio', 0) * RISK_WEIGHTS['acwr_ratio'] +
        risk_components.get('metric_drop', 0) * RISK_WEIGHTS['metric_drop'] +
        risk_components.get('injury_history_severity', 0) * RISK_WEIGHTS['injury_history_severity'] +
        risk_components.get('sentiment_signal', 0) * RISK_WEIGHTS['sentiment_signal']
    )
    
    # Ensure the score is logged back into the PerformanceMetric table
    session_uuid = str(uuid.uuid4()) # Use a new UUID for this prediction log
    
    db.session.add(PerformanceMetric(
        athlete_id=athlete_id,
        metric_name='InjuryRiskScore',
        value=final_risk_score,
        session_id=session_uuid,
        date_recorded=today
    ))
    db.session.commit()
    
    current_app.logger.info(f"Athlete {athlete_id} COMPOSITE RISK SCORE: {final_risk_score:.3f}")
    
    return round(final_risk_score, 4)