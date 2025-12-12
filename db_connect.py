import os
import json
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash
from flask import current_app

db = SQLAlchemy()

# --- DB MODELS ---
# Defining the structure of our tables using SQLAlchemy ORM (Object-Relational Mapping)

class User(db.Model):
    """Represents staff members (Admin, Coach, Grounds) with login credentials."""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(128), nullable=False)
    role = db.Column(db.String(50), nullable=False)  # 'Admin', 'Coach', 'Grounds', 'Athlete' (if direct login allowed)
    is_active = db.Column(db.Boolean, default=True)

    def __repr__(self):
        return f'<User {self.username} ({self.role})>'

class Athlete(db.Model):
    """Represents a registered athlete in the academy."""
    __tablename__ = 'athletes'
    
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(100), nullable=False)
    sport = db.Column(db.String(50), nullable=False) # 'Cricket', 'Hockey'
    membership_status = db.Column(db.String(50), default='Active') # Active, Paused, Lapsed
    contact_email = db.Column(db.String(120), unique=True, nullable=False)
    date_joined = db.Column(db.DateTime, default=db.func.current_timestamp())

    # Relationships (Allows easy lookup from Athlete object)
    performance_metrics = db.relationship('PerformanceMetric', backref='athlete', lazy=True)
    injuries = db.relationship('InjuryLog', backref='athlete', lazy=True)
    loaned_equipment = db.relationship('EquipmentLoan', backref='athlete', lazy=True)

    def __repr__(self):
        return f'<Athlete {self.full_name} ({self.sport})>'

class PerformanceMetric(db.Model):
    """Stores quantitative performance data (e.g., bowling speed, shot accuracy) uploaded via sync."""
    __tablename__ = 'performance_metrics'

    id = db.Column(db.Integer, primary_key=True)
    athlete_id = db.Column(db.Integer, db.ForeignKey('athletes.id'), nullable=False)
    metric_name = db.Column(db.String(80), nullable=False) # e.g., 'BowlingSpeed', 'ShotAccuracy'
    value = db.Column(db.Float, nullable=False)
    date_recorded = db.Column(db.DateTime, default=db.func.current_timestamp())
    session_id = db.Column(db.String(36)) # Links back to a logged session

    def __repr__(self):
        return f'<Metric {self.metric_name}: {self.value}>'

class Schedule(db.Model):
    """Stores all facility and coach bookings."""
    __tablename__ = 'schedules'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(100), nullable=False)
    resource_type = db.Column(db.String(50), nullable=False) # 'Pitch', 'Rink', 'Coach', 'MeetingRoom'
    resource_id = db.Column(db.Integer) # ID of the specific resource/coach
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    is_maintenance = db.Column(db.Boolean, default=False)
    ai_assigned = db.Column(db.Boolean, default=False) # Flag if AI dispatcher handled it

    def __repr__(self):
        return f'<Schedule {self.title} at {self.start_time.strftime("%Y-%m-%d %H:%M")}>'
        
class InjuryLog(db.Model):
    """Stores data necessary for the AI Risk Predictor and actual injuries."""
    __tablename__ = 'injury_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    athlete_id = db.Column(db.Integer, db.ForeignKey('athletes.id'), nullable=False)
    injury_type = db.Column(db.String(100), nullable=False) 
    severity = db.Column(db.Integer) # 1-5 scale
    date_occurred = db.Column(db.DateTime, nullable=False)
    # The AI will log its prediction here for comparison
    ai_risk_score_pre = db.Column(db.Float) 

    def __repr__(self):
        return f'<Injury {self.injury_type} for A{self.athlete_id}>'

class Configuration(db.Model):
    """Stores dynamic configuration loaded from pricing_rules.json initially."""
    __tablename__ = 'configurations'
    
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(100), unique=True, nullable=False)
    value = db.Column(db.String(255))
    last_updated = db.Column(db.DateTime, default=db.func.current_timestamp())

    def __repr__(self):
        return f'<Config {self.key}: {self.value}>'

class EquipmentLoan(db.Model):
    """Tracks the loan status of equipment (used by Tool #8)."""
    __tablename__ = 'equipment_loans'
    
    id = db.Column(db.Integer, primary_key=True)
    equipment_id = db.Column(db.String(100), nullable=False) # e.g., 'HockeyStick_105', 'CricketHelmet_22'
    athlete_id = db.Column(db.Integer, db.ForeignKey('athletes.id'), nullable=False)
    loan_time = db.Column(db.DateTime, default=db.func.current_timestamp())
    return_time = db.Column(db.DateTime)
    is_overdue = db.Column(db.Boolean, default=False)

    def __repr__(self):
        return f'<Loan E{self.equipment_id} to A{self.athlete_id}>'

# --- AUTHENTICATION UTILITIES (Used by main_app.py middleware) ---

def get_user_by_id(user_id: int):
    """Retrieves a user by their ID."""
    if user_id is None:
        return None
    with current_app.app_context():
        return db.session.get(User, user_id)

def get_user_by_username(username: str):
    """Retrieves a user by their username for login verification."""
    with current_app.app_context():
        return db.session.execute(
            db.select(User).filter_by(username=username)
        ).scalar_one_or_none()

def get_all_users():
    """Retrieves all users for the Admin Users API."""
    with current_app.app_context():
        return db.session.execute(db.select(User)).scalars().all()

# --- CONFIGURATION UTILITIES (Used by main_app.py and optimizers) ---

def get_pricing_rules():
    """Retrieves all configuration values for the pricing optimizer."""
    # This function is used by main_app and pricing_optimizer
    with current_app.app_context():
        configs = Configuration.query.all()
        
        # Deserialize values (JSON, float, int, or string)
        rules = {}
        for c in configs:
            try:
                # Attempt to load as JSON first
                rules[c.key] = json.loads(c.value)
            except json.JSONDecodeError:
                # Then attempt to load as float/int
                try:
                    rules[c.key] = float(c.value) if '.' in c.value else int(c.value) if c.value.isdigit() else c.value
                except ValueError:
                    rules[c.key] = c.value # Keep as string if all else fails
        
        return rules

def update_pricing_rules(new_data):
    """Updates configuration values in the database (called by main_app.py/admin config)."""
    with current_app.app_context():
        for key, value in new_data.items():
            config_item = Configuration.query.filter_by(key=key).first()
            
            # Serialize the value (especially important for dictionaries/lists)
            value_str = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
            
            if config_item:
                config_item.value = value_str
                config_item.last_updated = db.func.current_timestamp()
            else:
                new_config = Configuration(key=key, value=value_str)
                db.session.add(new_config)
        
        db.session.commit()
        return True

# --- DATABASE INITIALIZATION (Called only on main_app.py startup) ---

def init_db_command():
    """Creates tables and populates initial data."""
    app = current_app
    
    with app.app_context():
        # 1. Create all tables based on the models defined above
        db.create_all()
        print("Database structure verified. Tables created if they didn't exist.")

        # 2. Check and populate initial Admin and Coach users
        if User.query.count() == 0:
            print("Populating initial Admin/Coach users...")
            
            # Default Credentials: 
            # Admin: username 'admin', password 'password'
            # Coach: username 'alice', password 'coachpass'
            admin_user = User(
                full_name='System Admin',
                username='admin',
                password_hash=generate_password_hash('password'), 
                role='Admin'
            )
            coach_user = User(
                full_name='Coach Alice',
                username='alice',
                password_hash=generate_password_hash('coachpass'),
                role='Coach'
            )
            db.session.add_all([admin_user, coach_user])
            
            # Add a couple of initial Athletes
            athlete_cricket = Athlete(full_name='Ath B. Cricket', sport='Cricket', contact_email='b.cricket@aca.co')
            athlete_hockey = Athlete(full_name='Ath C. Hockey', sport='Hockey', contact_email='c.hockey@aca.co')
            db.session.add_all([athlete_cricket, athlete_hockey])
            
            db.session.commit()
            print("Default users and two Athletes created.")

        # 3. Check and populate initial pricing configuration from JSON file
        if Configuration.query.count() == 0:
            CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pricing_rules.json')
            
            try:
                with open(CONFIG_FILE, 'r') as f:
                    initial_rules = json.load(f)
                    
                configs_to_add = []
                for key, value in initial_rules.items():
                    # Ensure all values are stored as a serializable string
                    value_str = json.dumps(value) if isinstance(value, (dict, list)) else str(value)
                    configs_to_add.append(Configuration(key=key, value=value_str))
                    
                db.session.add_all(configs_to_add)
                db.session.commit()
                print("Initial configuration loaded from pricing_rules.json.")
                
            except FileNotFoundError:
                print(f"FATAL: pricing_rules.json not found. Check file path.")
            except Exception as e:
                print(f"Error loading initial configuration: {e}")