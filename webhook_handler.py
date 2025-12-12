import hmac
import hashlib
import json
from flask import request, current_app, Blueprint, jsonify
from queue_service import enqueue_task
from auth_service import generate_api_key

webhook_bp = Blueprint('webhook_handler', __name__)

# --- CONFIGURATION (Load secret keys from DB/Config for security) ---
WEBHOOK_SECRETS = {
    'payment_gateway': 'payment_secret_12345',
    'video_api_service': 'video_secret_56789'
}

# --- SECURITY UTILITY ---

def verify_webhook_signature(payload, signature, secret_key, algorithm=hashlib.sha256):
    """
    Verifies the HMAC signature provided by the sender against a locally calculated signature.
    This prevents replay attacks and unauthorized calls.
    
    Args:
        payload (bytes): The raw incoming JSON payload.
        signature (str): The signature provided in the header (e.g., 'X-Hub-Signature').
        secret_key (str): The shared secret key for the service.
        algorithm: The hash algorithm to use (e.g., hashlib.sha256).
        
    Returns:
        bool: True if the signature is valid, False otherwise.
    """
    if not signature:
        return False
        
    # Standard format: 'sha256=...'
    try:
        sig_type, sig_hash = signature.split('=', 1)
        if sig_type.lower() != algorithm.name:
            current_app.logger.error(f"Webhook signature algorithm mismatch: Expected {algorithm.name}, got {sig_type}")
            return False
    except ValueError:
        sig_hash = signature # Assume the hash is directly provided if no type prefix

    key_bytes = secret_key.encode('utf-8')
    
    # Calculate the expected signature
    calculated_hash = hmac.new(key_bytes, payload, algorithm).hexdigest()
    
    return hmac.compare_digest(calculated_hash, sig_hash)

# --- WEBHOOK ROUTE HANDLER ---

@webhook_bp.route('/webhooks/<service_name>', methods=['POST'])
def handle_webhook(service_name):
    """
    Generic endpoint for receiving and processing webhooks from different services.
    """
    service_name = service_name.lower()
    
    if service_name not in WEBHOOK_SECRETS:
        current_app.logger.warning(f"Webhook received for unknown service: {service_name}")
        return jsonify({"status": "error", "message": "Unknown service."}), 404

    secret_key = WEBHOOK_SECRETS[service_name]
    
    # Get the raw payload bytes for signature verification
    payload = request.get_data()
    
    # Signature is typically in a header, often prefixed (e.g., GitHub uses 'X-Hub-Signature-256')
    # We will look for a generic 'X-ProFix-Signature' header for simulation.
    signature = request.headers.get('X-ProFix-Signature', request.headers.get('X-Hub-Signature-256', ''))

    if not verify_webhook_signature(payload, signature, secret_key):
        current_app.logger.error(f"Webhook verification failed for {service_name}. Invalid signature.")
        return jsonify({"status": "error", "message": "Invalid signature."}), 401

    try:
        data = json.loads(payload.decode('utf-8'))
    except json.JSONDecodeError:
        current_app.logger.error(f"Failed to decode JSON payload from {service_name}.")
        return jsonify({"status": "error", "message": "Invalid JSON payload."}), 400

    current_app.logger.info(f"Webhook successfully received and verified from {service_name}.")

    # Dispatch to the appropriate processing queue
    if service_name == 'payment_gateway':
        # Example: Enqueue a task to update the invoice status
        task_id = enqueue_task('update_invoice_status', data)
    elif service_name == 'video_api_service':
        # Example: Enqueue a task to retrieve and log the completed biomechanics report
        task_id = enqueue_task('process_video_analysis_result', data)
    else:
        task_id = enqueue_task('handle_generic_webhook', data)

    return jsonify({"status": "success", "message": "Webhook processed, task queued.", "task_id": task_id}), 200

# Note: Remember to register this blueprint in main_app.py