import os
import json
import uuid
import random
import numpy as np
from datetime import datetime
from flask import current_app
from db_connect import db, Athlete, Configuration, get_pricing_rules # Import Athlete to potentially tag their sentiment

# --- CONFIGURATION & MODEL PARAMETERS ---

# Keywords and their simulated weight (representing a simplified NLP model's dictionary)
SENTIMENT_KEYWORDS = {
    # Positive words increase the score
    'great': 0.8, 'love': 0.7, 'excellent': 0.9, 'improving': 0.6, 'happy': 0.75, 'satisfied': 0.6,
    # Negative words decrease the score
    'frustrated': -0.8, 'disappointed': -0.9, 'slow': -0.5, 'expensive': -0.6, 'tired': -0.4, 'sore': -0.3, 'quitting': -1.0 
}

# The length of the text can also affect confidence
MIN_TEXT_LENGTH = 15 

# --- CORE AI FUNCTION ---

def analyze_customer_sentiment(text: str, communication_id: str = None) -> float:
    """
    Simulates a comprehensive NLP pipeline to analyze the emotional tone of text.
    
    Args:
        text: The string of text (e.g., athlete feedback, parent email).
        communication_id: Optional ID to log the source of the text.
        
    Returns:
        The sentiment polarity score (float between 0.0 and 1.0, where 1.0 is highly positive).
    """
    current_app.logger.info(f"Starting sentiment analysis for text length: {len(text)}.")

    if not text or len(text) < MIN_TEXT_LENGTH:
        # Not enough text to make a reliable prediction
        return 0.5 # Neutral score

    # 1. Preprocessing (Simulated)
    processed_text = text.lower().replace(',', '').replace('.', '').replace('!', '').split()
    
    # 2. Score Calculation (Simulated NLP Polarity Summation)
    total_score = 0.0
    found_keywords = []
    
    for word in processed_text:
        # Check against the simplified dictionary
        weight = SENTIMENT_KEYWORDS.get(word)
        if weight is not None:
            total_score += weight
            found_keywords.append((word, weight))

    # 3. Normalization
    
    # The maximum possible score is the sum of all positive weights (e.g., 5.0)
    # The minimum possible score is the sum of all negative weights (e.g., -5.0)
    # For simulation, let's normalize based on the number of words found.
    
    num_keywords = len(found_keywords)
    if num_keywords == 0:
        return 0.5 # Neutral if no keywords found

    # Normalize total score between -1.0 (most negative) and +1.0 (most positive)
    # In a real model, this normalization comes from training data.
    normalized_polarity = total_score / (num_keywords * 1.0) # Simple average of keyword weights
    
    # Convert polarity (-1.0 to 1.0) into a score (0.0 to 1.0)
    sentiment_score = (normalized_polarity + 1.0) / 2.0
    
    # Apply a small confidence dampener (e.g., if total score is low, push towards neutral)
    if abs(total_score) < 0.5:
        sentiment_score = 0.5 + (sentiment_score - 0.5) * 0.5
        
    # Ensure score remains within bounds
    final_score = np.clip(sentiment_score, 0.01, 0.99)
    
    current_app.logger.info(f"Sentiment result: Polarity {normalized_polarity:.2f} -> Score {final_score:.2f}")

    # 4. (Optional) Log the Result for the Churn Risk Model
    # In a real system, this would log to a "CommunicationLog" table.
    
    return round(final_score, 4)

def check_for_churn_risk(text: str) -> bool:
    """
    Analyzes sentiment and compares it against the academy's defined churn risk threshold.
    """
    sentiment = analyze_customer_sentiment(text)
    
    # Fetch the threshold from the Configuration table
    config = get_pricing_rules()
    CHURN_THRESHOLD = config.get('churn_risk_threshold_score', 0.40)
    
    # If the score is below the threshold, the risk is high (e.g., score of 0.35 is high risk if threshold is 0.40)
    is_at_risk = sentiment < CHURN_THRESHOLD
    
    if is_at_risk:
        current_app.logger.warning(f"HIGH CHURN RISK DETECTED: Sentiment {sentiment:.2f} is below threshold {CHURN_THRESHOLD}.")
        # The system would then enqueue a task to alert the Admin/Coach
        # e.g., enqueue_task('alert_admin', {'type': 'churn_risk', 'details': text})
        
    return is_at_risk