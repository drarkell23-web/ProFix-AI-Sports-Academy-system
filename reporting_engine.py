import os
import json
import uuid
import random
import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from flask import current_app
from db_connect import db, Schedule, PerformanceMetric, Configuration, get_pricing_rules

# --- CONFIGURATION ---
# Define the forecast horizon for predictive reports
FORECAST_DAYS = 90

# --- CORE REPORTING FUNCTION ---

def generate_predictive_report(report_type: str = 'Autonomous_Cycle_Report') -> dict:
    """
    Synthesizes data to generate a high-level report, including predictions.
    This is often triggered by worker_cli.py on a schedule.
    
    Args:
        report_type: The identifier for the report being generated.
        
    Returns:
        A dictionary containing the key metrics and forecasts.
    """
    current_app.logger.info(f"Starting predictive report generation: {report_type}")
    
    # 1. Fetch Current Configurations (Pricing and AI Sensitivity)
    config = get_pricing_rules()
    base_coach_rate = config.get('private_session_coach_tier_1_rate', 100)
    
    # 2. Fetch Historical and Future Scheduling Data
    now = datetime.now()
    past_90_days = now - timedelta(days=90)
    forecast_end = now + timedelta(days=FORECAST_DAYS)
    
    historical_schedules = db.session.execute(
        db.select(Schedule).filter(Schedule.start_time >= past_90_days)
    ).scalars().all()
    
    # 3. Calculate Historical Revenue and Utilization
    
    total_revenue_90_days = 0.0
    total_coach_hours = 0
    total_pitch_hours = 0
    
    for s in historical_schedules:
        duration_hours = (s.end_time - s.start_time).total_seconds() / 3600
        total_coach_hours += duration_hours if s.resource_type == 'Coach' else 0
        total_pitch_hours += duration_hours if 'Pitch' in s.resource_type else 0
        
        # Simple revenue simulation: price * duration (ignoring complexity like membership/discounts)
        if s.resource_type == 'Coach':
            total_revenue_90_days += base_coach_rate * duration_hours
        elif 'Pitch' in s.resource_type:
            total_revenue_90_days += config.get('resource_base_rate_cricket_pitch_per_hour', 50) * duration_hours
            
    # Simulate Total Available Hours (for utilization %)
    TOTAL_AVAILABLE_PITCH_HOURS_90_DAYS = 90 * 12 * 4 # 90 days * 12 peak hours * 4 resources
    
    utilization_pitch = total_pitch_hours / TOTAL_AVAILABLE_PITCH_HOURS_90_DAYS if TOTAL_AVAILABLE_PITCH_HOURS_90_DAYS > 0 else 0
    
    # 4. Synthesize AI Insights (Risk and Churn)
    
    # Average current Injury Risk Score for all active athletes
    avg_risk_score = db.session.execute(
        db.select(db.func.avg(PerformanceMetric.value))
        .filter(PerformanceMetric.metric_name == 'InjuryRiskScore')
        .order_by(PerformanceMetric.date_recorded.desc())
    ).scalar() or 0.0
    
    # Simulate Churn Risk Flag based on Sentiment (Requires the Sentiment Analyzer to run first)
    # A true system would count active churn risk alerts from a communication table.
    simulated_churn_alerts = random.randint(0, 5) # Simulate 0 to 5 current high-risk athletes

    # 5. Predictive Forecasting (Simple Linear Regression Simulation)
    
    # Simple linear forecast: assume the last 90 days' revenue trend continues
    daily_avg_revenue = total_revenue_90_days / 90
    predicted_revenue_next_90_days = daily_avg_revenue * FORECAST_DAYS
    
    # Introduce AI modifier: If average risk is high, predict lower revenue due to downtime/churn.
    RISK_PENALTY_FACTOR = avg_risk_score * 0.1 # Max 10% penalty if risk is 1.0
    final_predicted_revenue = predicted_revenue_next_90_days * (1 - RISK_PENALTY_FACTOR)
    
    # 6. Final Report Summary
    report_summary = {
        "report_id": str(uuid.uuid4()),
        "generation_time": datetime.now().isoformat(),
        "time_period_days": 90,
        
        "Financial_Historical_Revenue": round(total_revenue_90_days, 2),
        "Financial_Predicted_Revenue": round(final_predicted_revenue, 2),
        "Financial_Prediction_Confidence": 0.85, # Simulated confidence
        
        "Resource_Pitch_Utilization": round(utilization_pitch * 100, 2), # Percentage
        
        "AI_Avg_Injury_Risk_Score": round(avg_risk_score, 3),
        "AI_Active_Churn_Alerts": simulated_churn_alerts,
        
        "Action_Recommendation": "Maintain dynamic pricing. Coach review required for high-risk athletes."
    }

    current_app.logger.info(f"Report generated. Predicted Revenue: ${report_summary['Financial_Predicted_Revenue']:.2f}")

    # The worker will often call this report and then pass the result to pdf_service.py
    return report_summary