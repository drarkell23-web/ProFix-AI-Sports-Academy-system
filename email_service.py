import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from dotenv import load_dotenv
from flask import current_app

# --- CONFIGURATION (Load from settings.env) ---
ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(ROOT_DIR, 'settings.env')) 

SMTP_SERVER = os.getenv('SMTP_SERVER')
SMTP_PORT = int(os.getenv('SMTP_PORT', 587))
SMTP_USERNAME = os.getenv('SMTP_USERNAME')
SMTP_PASSWORD = os.getenv('SMTP_PASSWORD')
SENDER_EMAIL = os.getenv('SMTP_USERNAME', 'no-reply@profix-academy.com')

# --- CORE UTILITY FUNCTION ---

def send_email_notification(to_email: str, subject: str, body: str, attachment_path: str = None) -> bool:
    """
    Sends an email using the SMTP settings defined in settings.env.
    
    Args:
        to_email: The recipient's email address.
        subject: The email subject line.
        body: The email content (plain text or HTML).
        attachment_path: Optional path to a file (e.g., PDF report) to attach.
        
    Returns:
        True if the email was successfully sent, False otherwise.
    """
    
    if not all([SMTP_SERVER, SMTP_USERNAME, SMTP_PASSWORD]):
        current_app.logger.error("Email service configuration missing. Cannot send email.")
        return False
        
    try:
        # Create message container
        msg = MIMEMultipart()
        msg['From'] = SENDER_EMAIL
        msg['To'] = to_email
        msg['Subject'] = subject
        
        # Attach message body
        msg.attach(MIMEText(body, 'plain'))
        
        # Handle attachment
        if attachment_path and os.path.exists(attachment_path):
            current_app.logger.info(f"Attaching file: {os.path.basename(attachment_path)}")
            
            with open(attachment_path, 'rb') as attachment:
                part = MIMEBase('application', 'octet-stream')
                part.set_payload(attachment.read())
            
            encoders.encode_base64(part)
            
            # Use os.path.basename() to ensure the attached file name is clean
            part.add_header(
                'Content-Disposition',
                f"attachment; filename= {os.path.basename(attachment_path)}",
            )
            msg.attach(part)

        # Connect to the SMTP server
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()  # Upgrade to a secure connection
            server.login(SMTP_USERNAME, SMTP_PASSWORD)
            server.sendmail(SENDER_EMAIL, to_email, msg.as_string())
            
        current_app.logger.info(f"Email sent successfully to {to_email} with subject: '{subject}'")
        return True

    except Exception as e:
        current_app.logger.error(f"Email sending failed to {to_email}: {e}")
        return False


def send_password_reset_link(user_email: str, token: str):
    """
    Simulates sending a security-sensitive password reset link.
    """
    RESET_URL = f"https://profix-academy.com/reset?token={token}"
    subject = "ProFix Academy - Password Reset Request"
    body = f"""
    Dear User,

    You requested a password reset for your ProFix Academy account.
    Please click the link below to set a new password:

    {RESET_URL}

    This link is valid for 1 hour. If you did not request this, please ignore this email.

    ProFix Academy System
    """
    # This uses the core function defined above
    return send_email_notification(user_email, subject, body)