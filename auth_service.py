import os
import uuid
from flask import current_app

# --- Imports from the Database Layer ---
# This is a wrapper file; the actual logic resides in db_connect.py
# If the app grew, complex security checks (e.g., JWT generation) would live here.
from db_connect import User, get_user_by_id, get_user_by_username, get_all_users

# NOTE: The functions are imported directly above. 
# They are available via the 'from db_connect import ...' line.

# You can add utility functions here, such as password reset logic or JWT generation.

def generate_auth_token(user_id: int) -> str:
    """
    (Placeholder for future expansion) Generates a secure, short-lived token 
    for API authentication, often used by external tools. 
    Currently returns a UUID as a robust placeholder.
    """
    # In a full production system, this would use JWT and secret keys.
    return str(uuid.uuid4()) 

def check_permission(user_id: int, required_role: str) -> bool:
    """
    Verifies if a user has the necessary role for a specific action.
    This provides a secondary security layer outside of Flask decorators.
    """
    user = get_user_by_id(user_id)
    if not user:
        return False
        
    # Simple role check
    if required_role == 'Admin':
        return user.role == 'Admin'
    elif required_role == 'Coach':
        return user.role in ('Admin', 'Coach')
    
    return False