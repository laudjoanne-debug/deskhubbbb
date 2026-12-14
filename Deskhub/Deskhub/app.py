import os
import re
import secrets
import shutil
from datetime import date, datetime, timezone
from flask import Flask, make_response, render_template, redirect, url_for, flash, request, session, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import inspect, text

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, 'static')
UPLOAD_DIR = os.path.join(STATIC_DIR, 'uploads')
FALLBACK_UPLOAD_DIR = os.path.join(os.path.dirname(BASE_DIR), 'static', 'uploads')
STATE_EVIDENCE_DIR = os.path.join(os.path.dirname(__file__), 'instance', 'state_evidence')
STATE_EVIDENCE_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'pdf'}
MAX_STATE_EVIDENCE_BYTES = 10 * 1024 * 1024

app = Flask(__name__, template_folder='.', static_folder=STATIC_DIR)
app.config['SECRET_KEY'] = 'modern_gold_white_barangay_secret_key'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///barangay_desk_v4.db'
app.config['UPLOAD_FOLDER'] = UPLOAD_DIR
app.config['FALLBACK_UPLOAD_FOLDER'] = FALLBACK_UPLOAD_DIR
app.config['STATE_EVIDENCE_FOLDER'] = STATE_EVIDENCE_DIR
app.config['ALLOWED_EXTENSIONS'] = {'png', 'jpg', 'jpeg', 'webp'}

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['STATE_EVIDENCE_FOLDER'], exist_ok=True)
db = SQLAlchemy(app)

# DATABASE MODELS
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    first_name = db.Column(db.String(50), nullable=False)
    middle_name = db.Column(db.String(50), default='N/A')
    last_name = db.Column(db.String(50), nullable=False)
    suffix = db.Column(db.String(10), default='')
    dob = db.Column(db.String(15), nullable=False)
    gender = db.Column(db.String(15), nullable=False)
    purok_address = db.Column(db.String(100), nullable=False)
    phone_number = db.Column(db.String(20), nullable=False)
    email_address = db.Column(db.String(120), unique=True, nullable=False)
    religion = db.Column(db.String(50), nullable=False)
    city_municipality = db.Column(db.String(50), nullable=False)
    state_province = db.Column(db.String(50), nullable=False)
    postal_code = db.Column(db.String(10), nullable=False)
    current_address = db.Column(db.String(150), nullable=True)
    current_city_municipality = db.Column(db.String(50), nullable=True)
    current_state_province = db.Column(db.String(50), nullable=True)
    current_postal_code = db.Column(db.String(10), nullable=True)
    
    username = db.Column(db.String(50), unique=True, nullable=False)
    password_hash = db.Column(db.String(250), nullable=False)
    
    role = db.Column(db.String(20), default='Resident')
    status = db.Column(db.String(20), default='Pending')
    profile_picture = db.Column(db.String(200), nullable=True)
    valid_id = db.Column(db.String(200), nullable=True)

    # Categories assigned by Admin
    cat_medical = db.Column(db.Boolean, default=False)
    cat_pwd = db.Column(db.Boolean, default=False)
    cat_senior = db.Column(db.Boolean, default=False)
    cat_disaster = db.Column(db.Boolean, default=False)

class Announcement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    description = db.Column(db.Text, nullable=True)
    content = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='Active')
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

class BeneficiaryAnnouncement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    # Comma-separated user IDs of included residents
    resident_ids = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False, default='Published')

class StateRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    cat_medical = db.Column(db.Boolean, default=False)
    cat_pwd = db.Column(db.Boolean, default=False)
    cat_senior = db.Column(db.Boolean, default=False)
    cat_disaster = db.Column(db.Boolean, default=False)
    evidence_1 = db.Column(db.String(200), nullable=False)
    evidence_2 = db.Column(db.String(200), nullable=True)
    evidence_3 = db.Column(db.String(200), nullable=True)
    status = db.Column(db.String(20), default='Pending') # Pending, Approved, Rejected
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    user = db.relationship('User', backref='state_requests')
    review_history = db.relationship(
        'StateRequestReview',
        back_populates='state_request',
        cascade='all, delete-orphan',
        order_by='StateRequestReview.created_at.desc()',
    )

class StateRequestReview(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    state_request_id = db.Column(db.Integer, db.ForeignKey('state_request.id'), nullable=False)
    admin_user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    status = db.Column(db.String(20), nullable=False)
    remarks = db.Column(db.String(1000), nullable=True)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    state_request = db.relationship('StateRequest', back_populates='review_history')
    admin_user = db.relationship('User')

class DocumentRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    reference_number = db.Column(db.String(32), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    document_type = db.Column(db.String(100), nullable=False)
    purpose = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(30), default='Submitted', nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    user = db.relationship('User', backref='document_requests')

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    account = db.Column(db.String(50), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    activity = db.Column(db.String(300), nullable=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

def allowed_file(filename):
    if not filename or '.' not in filename:
        return False
    return filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

def is_valid_image_upload(file_obj):
    """Validate the image signature as well as the uploaded filename extension."""
    if not file_obj or not file_obj.filename or not allowed_file(file_obj.filename):
        return False
    try:
        file_obj.stream.seek(0)
        header = file_obj.stream.read(12)
        file_obj.stream.seek(0)
    except (OSError, AttributeError):
        return False
    extension = file_obj.filename.rsplit('.', 1)[1].lower()
    if extension == 'png':
        return header.startswith(b'\x89PNG\r\n\x1a\n')
    if extension in {'jpg', 'jpeg'}:
        return header.startswith(b'\xff\xd8\xff')
    if extension == 'webp':
        return header.startswith(b'RIFF') and header[8:12] == b'WEBP'
    return False

def safe_state_evidence_filename(stored_value):
    """Return a safe evidence basename with a supported evidence extension."""
    if not stored_value or not isinstance(stored_value, str):
        return None
    normalized = stored_value.strip().replace('\\', '/')
    filename = os.path.basename(normalized)
    if not filename or filename in ('.', '..') or '.' not in filename:
        return None
    if filename.rsplit('.', 1)[1].lower() not in STATE_EVIDENCE_EXTENSIONS:
        return None
    return filename

def is_valid_state_evidence_upload(file_obj):
    if not file_obj or not file_obj.filename:
        return False
    raw_name = os.path.basename(file_obj.filename.replace('\\', '/'))
    if '.' not in raw_name:
        return False
    extension = raw_name.rsplit('.', 1)[1].lower()
    if extension not in STATE_EVIDENCE_EXTENSIONS:
        return False

    try:
        file_obj.stream.seek(0, os.SEEK_END)
        file_size = file_obj.stream.tell()
        file_obj.stream.seek(0)
        if file_size == 0 or file_size > MAX_STATE_EVIDENCE_BYTES:
            return False
        if extension == 'pdf':
            valid_pdf = file_obj.stream.read(5).startswith(b'%PDF-')
            file_obj.stream.seek(0)
            return valid_pdf
    except (OSError, AttributeError):
        return False

    return is_valid_image_upload(file_obj)

def save_state_evidence_file(file_obj, prefix):
    if not is_valid_state_evidence_upload(file_obj):
        return None

    raw_name = os.path.basename(file_obj.filename.replace('\\', '/'))
    extension = raw_name.rsplit('.', 1)[1].lower()
    stem = secure_filename(os.path.splitext(raw_name)[0]) or 'evidence'
    destination_dir = app.config['STATE_EVIDENCE_FOLDER']
    os.makedirs(destination_dir, exist_ok=True)

    for _ in range(5):
        filename = f"{prefix}_{secrets.token_hex(8)}_{stem}.{extension}"
        dest_path = os.path.join(destination_dir, filename)
        if not os.path.exists(dest_path):
            break
    else:
        return None

    try:
        file_obj.save(dest_path)
        if not os.path.isfile(dest_path) or os.path.getsize(dest_path) == 0:
            if os.path.exists(dest_path):
                os.remove(dest_path)
            return None
        return filename
    except OSError:
        if os.path.exists(dest_path):
            os.remove(dest_path)
        return None

def remove_state_evidence_file(filename):
    safe_name = safe_state_evidence_filename(filename)
    if not safe_name:
        return
    file_path = os.path.join(app.config['STATE_EVIDENCE_FOLDER'], safe_name)
    if os.path.isfile(file_path):
        os.remove(file_path)

def extract_safe_upload_filename(stored_value):
    """Normalize a stored filename or legacy relative/Windows path into a safe basename."""
    if not stored_value or not isinstance(stored_value, str):
        return None
    normalized = stored_value.strip().replace('\\', '/')
    if not normalized:
        return None
    filename = os.path.basename(normalized)
    if not filename or filename in ('.', '..') or not allowed_file(filename):
        return None
    return filename

def resolve_upload_location(stored_value):
    """Return (directory, filename) if the uploaded image exists and is non-empty, else None."""
    filename = extract_safe_upload_filename(stored_value)
    if not filename:
        return None

    candidate_dirs = [app.config['UPLOAD_FOLDER']]
    fallback_dir = app.config.get('FALLBACK_UPLOAD_FOLDER')
    if fallback_dir and os.path.abspath(fallback_dir) != os.path.abspath(app.config['UPLOAD_FOLDER']):
        candidate_dirs.append(fallback_dir)

    for directory in candidate_dirs:
        if not os.path.isdir(directory):
            continue
        file_path = os.path.join(directory, filename)
        if os.path.isfile(file_path):
            try:
                if os.path.getsize(file_path) > 0:
                    return directory, filename
            except OSError:
                continue
    return None

def get_upload_url(stored_value):
    """Return a Flask URL for an existing uploaded image, or None if missing/invalid."""
    resolved = resolve_upload_location(stored_value)
    if not resolved:
        return None
    _, filename = resolved
    return url_for('uploaded_file', filename=filename)

@app.context_processor
def inject_upload_helpers():
    return {
        'get_upload_url': get_upload_url,
    }

def save_uploaded_file(file_obj, prefix):
    if not file_obj or not file_obj.filename:
        return None

    raw_name = os.path.basename(file_obj.filename.replace('\\', '/'))
    if not allowed_file(raw_name):
        return None

    ext = raw_name.rsplit('.', 1)[1].lower()
    stem = secure_filename(os.path.splitext(raw_name)[0]) or 'image'
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    for _ in range(5):
        filename = f"{prefix}_{secrets.token_hex(6)}_{stem}.{ext}"
        dest_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        if not os.path.exists(dest_path):
            break

    try:
        file_obj.save(dest_path)
        if not os.path.isfile(dest_path) or os.path.getsize(dest_path) == 0:
            if os.path.exists(dest_path):
                os.remove(dest_path)
            return None
        return filename
    except OSError:
        if os.path.exists(dest_path):
            try:
                os.remove(dest_path)
            except OSError:
                pass
        return None

def remove_uploaded_file(filename):
    """Clean up a newly saved upload if a subsequent validation/upload step fails."""
    if not filename:
        return
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.isfile(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass

UPPERCASE_RESIDENT_FIELDS = (
    'first_name',
    'middle_name',
    'last_name',
    'purok_address',
    'state_province',
    'city_municipality',
    'current_address',
    'current_state_province',
    'current_city_municipality',
    'religion',
)

def to_uppercase_text(value):
    """Convert lowercase letters to uppercase without altering other characters."""
    if value is None:
        return None
    return value.upper()

def record_audit(activity, user=None, account=None, role=None):
    actor_id = user.id if user else session.get('user_id')
    actor_account = account or (user.username if user else session.get('username')) or 'Unknown account'
    actor_role = role or (user.role if user else session.get('role')) or 'Guest'
    if actor_account == 'Unknown account' and actor_id:
        actor = db.session.get(User, actor_id)
        if actor:
            actor_account = actor.username
            actor_role = actor.role
    db.session.add(AuditLog(
        user_id=actor_id,
        account=actor_account,
        role=actor_role,
        activity=activity,
    ))

def migrate_existing_user_addresses():
    """Add address fields to existing SQLite databases without replacing resident data."""
    inspector = inspect(db.engine)
    if 'user' not in inspector.get_table_names():
        return
    existing_columns = {column['name'] for column in inspector.get_columns('user')}
    address_columns = {
        'current_address': 'VARCHAR(150)',
        'current_city_municipality': 'VARCHAR(50)',
        'current_state_province': 'VARCHAR(50)',
        'current_postal_code': 'VARCHAR(10)',
    }
    with db.engine.begin() as connection:
        for column_name, column_type in address_columns.items():
            if column_name not in existing_columns:
                connection.execute(text(f'ALTER TABLE user ADD COLUMN {column_name} {column_type}'))

def migrate_existing_announcements():
    """Add announcement editing fields to existing SQLite databases."""
    inspector = inspect(db.engine)
    if 'announcement' not in inspector.get_table_names():
        return
    existing_columns = {column['name'] for column in inspector.get_columns('announcement')}
    announcement_columns = {
        'description': 'TEXT',
        'status': "VARCHAR(20) NOT NULL DEFAULT 'Active'",
    }
    with db.engine.begin() as connection:
        for column_name, column_type in announcement_columns.items():
            if column_name not in existing_columns:
                connection.execute(
                    text(f'ALTER TABLE announcement ADD COLUMN {column_name} {column_type}')
                )

def migrate_existing_beneficiary_announcements():
    """Mark existing beneficiary notices as published without replacing their records."""
    inspector = inspect(db.engine)
    if 'beneficiary_announcement' not in inspector.get_table_names():
        return
    existing_columns = {
        column['name'] for column in inspector.get_columns('beneficiary_announcement')
    }
    if 'status' not in existing_columns:
        with db.engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE beneficiary_announcement "
                "ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'Published'"
            ))

def migrate_existing_state_evidence_files():
    """Move state evidence out of public upload directories without changing stored names."""
    public_directories = [app.config['UPLOAD_FOLDER']]
    fallback_dir = app.config.get('FALLBACK_UPLOAD_FOLDER')
    if fallback_dir and os.path.abspath(fallback_dir) not in {
        os.path.abspath(directory) for directory in public_directories
    }:
        public_directories.append(fallback_dir)

    private_dir = app.config['STATE_EVIDENCE_FOLDER']
    os.makedirs(private_dir, exist_ok=True)
    evidence_fields = ('evidence_1', 'evidence_2', 'evidence_3')

    def preserve_resident_upload_references(source_path, filename):
        matching_references = []
        for resident_id, profile_picture, valid_id in User.query.with_entities(
            User.id, User.profile_picture, User.valid_id
        ).all():
            if extract_safe_upload_filename(profile_picture) == filename:
                matching_references.append((resident_id, 'profile_picture'))
            if extract_safe_upload_filename(valid_id) == filename:
                matching_references.append((resident_id, 'valid_id'))
        if not matching_references:
            return

        extension = filename.rsplit('.', 1)[1].lower()
        stem = (secure_filename(os.path.splitext(filename)[0]) or 'resident-upload')[:80]
        replacement_name = None
        for _ in range(5):
            candidate = f"resident_{secrets.token_hex(8)}_{stem}.{extension}"
            candidate_path = os.path.join(app.config['UPLOAD_FOLDER'], candidate)
            if not os.path.exists(candidate_path):
                shutil.copy2(source_path, candidate_path)
                replacement_name = candidate
                break
        if replacement_name is None:
            raise RuntimeError(f'Could not preserve resident upload {filename} during evidence migration.')

        for resident_id, field in matching_references:
            resident = db.session.get(User, resident_id)
            if resident:
                setattr(resident, field, replacement_name)
        db.session.commit()

    for state_request in StateRequest.query.all():
        for field in evidence_fields:
            filename = safe_state_evidence_filename(getattr(state_request, field))
            if not filename:
                continue

            private_path = os.path.join(private_dir, filename)
            for public_dir in public_directories:
                public_path = os.path.join(public_dir, filename)
                if not os.path.isfile(public_path):
                    continue
                preserve_resident_upload_references(public_path, filename)
                if os.path.isfile(private_path):
                    os.remove(public_path)
                else:
                    os.replace(public_path, private_path)

PHONE_NUMBER_PATTERN = re.compile(r'^(?:09\d{9}|\+639\d{9})$')
EMAIL_PATTERN = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
REGISTRATION_SUFFIXES = {'', 'Jr.', 'Sr.', 'II', 'III', 'IV', 'V'}
DOCUMENT_TYPES = {
    'Barangay Clearance',
    'Certificate of Residency',
    'Certificate of Indigency',
    'Barangay Business Permit / Clearance',
    'First-Time Jobseeker Certificate',
}
DOCUMENT_REQUEST_STATUSES = {'Submitted', 'Processing', 'Ready for Pickup', 'Completed', 'Rejected'}

@db.event.listens_for(User, 'before_insert')
@db.event.listens_for(User, 'before_update')
def enforce_resident_uppercase_on_save(mapper, connection, target):
    """Ensure resident demographic/address fields are always stored in uppercase."""
    if target.role == 'Admin':
        return
    for field in UPPERCASE_RESIDENT_FIELDS:
        value = getattr(target, field, None)
        if isinstance(value, str):
            setattr(target, field, value.upper())

# ROUTES
@app.route('/uploads/<path:filename>')
def uploaded_file(filename):
    resolved = resolve_upload_location(filename)
    if not resolved:
        abort(404)
    directory, safe_name = resolved
    return send_from_directory(directory, safe_name)

@app.route(
    '/state-requests/<int:req_id>/evidence/<int:slot>',
    endpoint='state_evidence_file',
)
def state_evidence_file(req_id, slot):
    if session.get('user_id') is None or session.get('role') not in {'Admin', 'Resident'}:
        abort(403)
    if slot not in {1, 2, 3}:
        abort(404)

    state_request = StateRequest.query.get_or_404(req_id)
    if (
        session.get('role') == 'Resident'
        and state_request.user_id != session.get('user_id')
    ):
        abort(404)

    filename = safe_state_evidence_filename(
        getattr(state_request, f'evidence_{slot}')
    )
    if not filename:
        abort(404)

    file_path = os.path.join(app.config['STATE_EVIDENCE_FOLDER'], filename)
    if not os.path.isfile(file_path):
        abort(404)

    extension = filename.rsplit('.', 1)[1].lower()
    mimetype = 'application/pdf' if extension == 'pdf' else {
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png',
        'webp': 'image/webp',
    }[extension]
    response = send_from_directory(
        app.config['STATE_EVIDENCE_FOLDER'],
        filename,
        mimetype=mimetype,
        as_attachment=False,
    )
    response.headers['Content-Disposition'] = f'inline; filename="state-evidence-{slot}.{extension}"'
    response.headers['Cache-Control'] = 'private, no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    return response

@app.route('/')
def home():
    if 'user_id' in session:
        if session['role'] == 'Admin':
            return redirect(url_for('admin_dashboard'))
        return redirect(url_for('resident_hub'))
    return redirect(url_for('login'))

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        form_value = lambda name: (request.form.get(name) or '').strip()
        username = form_value('username')
        password = request.form.get('password') or ''
        confirm_password = request.form.get('confirm_password') or ''
        email = form_value('email_address').lower()
        phone_number = re.sub(r'[\s()-]', '', form_value('phone_number'))
        errors = []

        required_fields = {
            'first_name': 'Enter your first name.',
            'middle_name': 'Enter your middle name or type N/A.',
            'last_name': 'Enter your last name.',
            'dob': 'Choose your date of birth.',
            'gender': 'Select your gender.',
            'religion': 'Enter your religion.',
            'home_address': 'Enter your home house, street, or purok address.',
            'home_city_municipality': 'Enter your home city or municipality.',
            'home_state_province': 'Enter your home province.',
            'home_postal_code': 'Enter your home postal code.',
            'current_address': 'Enter your current house, street, or purok address.',
            'current_city_municipality': 'Enter your current city or municipality.',
            'current_state_province': 'Enter your current province.',
            'current_postal_code': 'Enter your current postal code.',
            'phone_number': 'Enter your phone number.',
            'email_address': 'Enter your email address.',
            'username': 'Choose a username.',
            'password': 'Create a password.',
            'confirm_password': 'Re-enter your password to confirm it.',
        }
        for field_name, message in required_fields.items():
            if not form_value(field_name) and field_name not in {'password', 'confirm_password'}:
                errors.append(message)
        if not password:
            errors.append(required_fields['password'])
        if not confirm_password:
            errors.append(required_fields['confirm_password'])

        first_name = form_value('first_name')
        middle_name = form_value('middle_name') or 'N/A'
        last_name = form_value('last_name')
        gender = form_value('gender')
        dob_value = form_value('dob')
        suffix = form_value('suffix')
        if first_name and not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,49}", first_name):
            errors.append('First name may contain letters, spaces, apostrophes, periods, and hyphens only.')
        if middle_name != 'N/A' and not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,49}", middle_name):
            errors.append('Middle name may contain letters, spaces, apostrophes, periods, and hyphens only, or be N/A.')
        if last_name and not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,49}", last_name):
            errors.append('Last name may contain letters, spaces, apostrophes, periods, and hyphens only.')
        if gender and gender not in {'Male', 'Female', 'Other'}:
            errors.append('Select Male, Female, or Other for gender.')
        if suffix not in REGISTRATION_SUFFIXES:
            errors.append('Choose a suffix from the list, or leave the suffix blank.')
        if dob_value:
            try:
                birth_date = date.fromisoformat(dob_value)
                if birth_date > date.today():
                    errors.append('Date of birth cannot be in the future.')
            except ValueError:
                errors.append('Enter a valid date of birth using the date picker.')
        if form_value('religion') and len(form_value('religion')) > 50:
            errors.append('Religion must be 50 characters or fewer.')
        if phone_number and not PHONE_NUMBER_PATTERN.fullmatch(phone_number):
            errors.append('Enter a valid Philippine mobile number, such as 09123456789 or +639123456789.')
        elif phone_number.startswith('+63'):
            phone_number = '0' + phone_number[3:]
        if email and (len(email) > 120 or not EMAIL_PATTERN.fullmatch(email)):
            errors.append('Enter a valid email address, such as name@example.com.')

        address_fields = (
            ('home_address', 'Home address', 100),
            ('home_city_municipality', 'Home city or municipality', 50),
            ('home_state_province', 'Home province', 50),
            ('home_postal_code', 'Home postal code', 10),
            ('current_address', 'Current address', 150),
            ('current_city_municipality', 'Current city or municipality', 50),
            ('current_state_province', 'Current province', 50),
            ('current_postal_code', 'Current postal code', 10),
        )
        for field_name, label, max_length in address_fields:
            value = form_value(field_name)
            if value and len(value) > max_length:
                errors.append(f'{label} must be {max_length} characters or fewer.')
        for field_name, label in (
            ('home_postal_code', 'Home postal code'),
            ('current_postal_code', 'Current postal code'),
        ):
            value = form_value(field_name)
            if value and not re.fullmatch(r'\d{4}', value):
                errors.append(f'{label} must contain exactly four digits.')
        if username and not 8 <= len(username) <= 50:
            errors.append('Username must be between 8 and 50 characters.')
        elif username and User.query.filter_by(username=username).first():
            errors.append('That username is already taken. Choose another username.')
        if email and EMAIL_PATTERN.fullmatch(email) and User.query.filter_by(email_address=email).first():
            errors.append('That email address is already registered. Use another email address.')
        if password and len(password) < 8:
            errors.append('Password must be at least 8 characters long.')
        elif password and not password.isalnum():
            errors.append('Password may contain letters and numbers only.')
        if password and confirm_password and password != confirm_password:
            errors.append('Password and confirm password do not match.')

        pic_file = request.files.get('profile_picture')
        id_file = request.files.get('valid_id')
        if not pic_file or not pic_file.filename:
            errors.append('Upload a selfie so staff can verify your identity.')
        elif not is_valid_image_upload(pic_file):
            errors.append('Selfie must be a readable JPG, JPEG, PNG, or WEBP image.')
        if not id_file or not id_file.filename:
            errors.append('Upload a valid identification document.')
        elif not is_valid_image_upload(id_file):
            errors.append('Identification document must be a readable JPG, JPEG, PNG, or WEBP image.')

        if errors:
            for message in errors:
                flash(message, 'danger')
            return redirect(url_for('register'))

        pic_filename = save_uploaded_file(pic_file, 'pic')
        if not pic_filename:
            flash('We could not save your selfie. Choose a readable, non-empty image and try again.', 'danger')
            return redirect(url_for('register'))

        id_filename = save_uploaded_file(id_file, 'id')
        if not id_filename:
            remove_uploaded_file(pic_filename)
            flash('We could not save your identification image. Choose a readable, non-empty image and try again.', 'danger')
            return redirect(url_for('register'))

        new_resident = User(
            first_name=to_uppercase_text(first_name),
            middle_name=to_uppercase_text(middle_name),
            last_name=to_uppercase_text(last_name),
            suffix=suffix,
            dob=dob_value,
            gender=gender,
            purok_address=to_uppercase_text(form_value('home_address')),
            phone_number=phone_number,
            email_address=email,
            religion=to_uppercase_text(form_value('religion')),
            city_municipality=to_uppercase_text(form_value('home_city_municipality')),
            state_province=to_uppercase_text(form_value('home_state_province')),
            postal_code=form_value('home_postal_code'),
            current_address=to_uppercase_text(form_value('current_address')),
            current_city_municipality=to_uppercase_text(form_value('current_city_municipality')),
            current_state_province=to_uppercase_text(form_value('current_state_province')),
            current_postal_code=form_value('current_postal_code'),
            username=username,
            password_hash=generate_password_hash(password),
            profile_picture=pic_filename,
            valid_id=id_filename
        )
        db.session.add(new_resident)
        db.session.flush()
        record_audit('Submitted resident account registration', user=new_resident)
        db.session.commit()
        flash('Registration submitted successfully. Please wait for an administrator to verify your account.', 'info')
        return redirect(url_for('login'))
        
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = (request.form.get('username') or '').strip()
        password = request.form.get('password') or ''
        if not username:
            flash('Enter your username to sign in.', 'danger')
            return render_template('login.html')
        if not password:
            flash('Enter your password to sign in.', 'danger')
            return render_template('login.html')
        
        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['role'] = user.role
            session['username'] = user.username
            session['name'] = f"{user.first_name} {user.last_name}"
            record_audit('Signed in', user=user)
            db.session.commit()
            
            if user.role == 'Admin':
                return redirect(url_for('admin_dashboard'))
            return redirect(url_for('resident_hub'))
        
        flash('The username or password is incorrect. Check your details and try again, or visit the barangay hall for account assistance.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    if session.get('user_id'):
        record_audit('Signed out')
        db.session.commit()
    session.clear()
    flash('Logged out successfully.', 'success')
    return redirect(url_for('login'))

@app.route('/resident-hub')
def resident_hub():
    if 'user_id' not in session or session['role'] != 'Resident':
        return redirect(url_for('login'))
    
    user = User.query.get(session['user_id'])
    announcements = Announcement.query.filter_by(status='Active').order_by(Announcement.created_at.desc()).all()
    beneficiary_announcements = BeneficiaryAnnouncement.query.filter_by(
        status='Published'
    ).order_by(BeneficiaryAnnouncement.created_at.desc()).all()
    
    # Map beneficiary announcements with names only
    ben_data = []
    for ba in beneficiary_announcements:
        ids = [int(i) for i in ba.resident_ids.split(',') if i.strip().isdigit()]
        beneficiaries = User.query.filter(User.id.in_(ids)).all()
        names = [f"{b.first_name} {b.middle_name} {b.last_name} {b.suffix}".strip() for b in beneficiaries]
        ben_data.append({
            'id': ba.id,
            'title': ba.title,
            'description': ba.description,
            'created_at': ba.created_at,
            'status': ba.status,
            'names': names
        })

    my_requests = StateRequest.query.filter_by(user_id=user.id).order_by(StateRequest.created_at.desc()).all()
    document_requests = DocumentRequest.query.filter_by(user_id=user.id).order_by(DocumentRequest.created_at.desc()).all()

    return render_template('resident_hub.html', 
                           user=user, 
                           announcements=announcements, 
                           beneficiary_announcements=ben_data,
                           my_requests=my_requests,
                           document_requests=document_requests)

@app.route('/resident/document-request', methods=['POST'])
def submit_document_request():
    if 'user_id' not in session or session.get('role') != 'Resident':
        flash('Sign in with a resident account to request a document.', 'warning')
        return redirect(url_for('login'))

    user = db.session.get(User, session['user_id'])
    if not user or user.status != 'Approved':
        flash('Your resident account must be approved before requesting documents.', 'warning')
        return redirect(url_for('resident_hub'))

    document_type = (request.form.get('document_type') or '').strip()
    purpose = (request.form.get('purpose') or '').strip()
    errors = []
    if document_type not in DOCUMENT_TYPES:
        errors.append('Select a document from the available Barangay Services list.')
    if not purpose:
        errors.append('Explain the purpose of your document request.')
    elif len(purpose) > 500:
        errors.append('Request purpose must be 500 characters or fewer.')
    for message in errors:
        flash(message, 'danger')
    if errors:
        return redirect(url_for('resident_hub'))

    reference_number = f"BDH-{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(8).upper()}"
    document_request = DocumentRequest(
        reference_number=reference_number,
        user_id=user.id,
        document_type=document_type,
        purpose=purpose,
    )
    db.session.add(document_request)
    record_audit(f'Submitted {document_type} request ({reference_number})', user=user)
    db.session.commit()
    flash(f'Document request submitted. Your reference number is {reference_number}.', 'success')
    return redirect(url_for('request_receipt', request_id=document_request.id))

@app.route('/resident/document-request/<int:request_id>/receipt')
def request_receipt(request_id):
    if 'user_id' not in session or session.get('role') not in {'Resident', 'Admin'}:
        flash('Sign in with your account to view this request receipt.', 'warning')
        return redirect(url_for('login'))
    request_query = DocumentRequest.query.filter_by(id=request_id)
    if session.get('role') == 'Resident':
        request_query = request_query.filter_by(user_id=session['user_id'])
    document_request = request_query.first_or_404()
    response = make_response(render_template(
        'request_receipt.html',
        document_request=document_request,
        user=document_request.user,
    ))
    if request.args.get('download') == '1':
        response.headers['Content-Disposition'] = (
            f'attachment; filename="{document_request.reference_number}-receipt.html"'
        )
    return response

@app.route('/resident/submit-state-request', methods=['POST'])
def submit_state_request():
    if 'user_id' not in session or session['role'] != 'Resident':
        return redirect(url_for('login'))

    selected_categories = (
        'cat_medical',
        'cat_pwd',
        'cat_senior',
        'cat_disaster',
    )
    if not any(request.form.get(category) for category in selected_categories):
        flash('Select at least one state category before submitting your request.', 'danger')
        return redirect(url_for('resident_hub'))

    evidence_files = [
        request.files.get('evidence_1'),
        request.files.get('evidence_2'),
        request.files.get('evidence_3'),
    ]
    for index, file_obj in enumerate(evidence_files):
        has_file = bool(file_obj and file_obj.filename)
        if index == 0 and not has_file:
            flash('Upload at least one readable JPG, JPEG, PNG, WEBP, or PDF evidence file.', 'danger')
            return redirect(url_for('resident_hub'))
        if has_file and not is_valid_state_evidence_upload(file_obj):
            flash(
                f'Evidence file {index + 1} must be a readable JPG, JPEG, PNG, WEBP, or PDF file no larger than 10 MB.',
                'danger',
            )
            return redirect(url_for('resident_hub'))

    saved_evidence = []
    for index, file_obj in enumerate(evidence_files, start=1):
        if not file_obj or not file_obj.filename:
            saved_evidence.append(None)
            continue
        filename = save_state_evidence_file(file_obj, f'ev{index}')
        if not filename:
            for saved_filename in saved_evidence:
                remove_state_evidence_file(saved_filename)
            flash(f'We could not save evidence file {index}. Choose a readable file and try again.', 'danger')
            return redirect(url_for('resident_hub'))
        saved_evidence.append(filename)

    req = StateRequest(
        user_id=session['user_id'],
        cat_medical=bool(request.form.get('cat_medical')),
        cat_pwd=bool(request.form.get('cat_pwd')),
        cat_senior=bool(request.form.get('cat_senior')),
        cat_disaster=bool(request.form.get('cat_disaster')),
        evidence_1=saved_evidence[0],
        evidence_2=saved_evidence[1],
        evidence_3=saved_evidence[2],
    )
    db.session.add(req)
    record_audit('Submitted state validation request', user=User.query.get(session['user_id']))
    db.session.commit()
    flash('State request submitted successfully for administrative review.', 'success')
    return redirect(url_for('resident_hub'))

@app.route('/admin-dashboard')
def admin_dashboard():
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    pending_users = User.query.filter_by(status='Pending', role='Resident').all()
    approved_residents = User.query.filter_by(status='Approved', role='Resident').all()
    all_residents = User.query.filter_by(role='Resident').all()
    
    announcements = Announcement.query.order_by(Announcement.created_at.desc()).all()
    beneficiary_records = BeneficiaryAnnouncement.query.order_by(
        BeneficiaryAnnouncement.created_at.desc()
    ).all()
    resident_by_id = {resident.id: resident for resident in all_residents}
    beneficiary_announcements = []
    for record in beneficiary_records:
        resident_ids = [
            int(value) for value in record.resident_ids.split(',')
            if value.strip().isdigit()
        ]
        beneficiaries = []
        for resident_id in resident_ids:
            resident = resident_by_id.get(resident_id)
            if resident:
                full_name = ' '.join(filter(None, (
                    resident.first_name,
                    resident.middle_name if resident.middle_name != 'N/A' else '',
                    resident.last_name,
                    resident.suffix,
                )))
                beneficiaries.append({
                    'id': resident.id,
                    'name': full_name,
                    'purok_address': resident.purok_address,
                    'status': resident.status,
                })
            else:
                beneficiaries.append({
                    'id': resident_id,
                    'name': f'Resident ID {resident_id} (record unavailable)',
                    'purok_address': '',
                    'status': '',
                })
        beneficiary_announcements.append({
            'id': record.id,
            'title': record.title,
            'description': record.description,
            'created_at': record.created_at,
            'resident_ids': ','.join(str(resident_id) for resident_id in resident_ids),
            'status': record.status,
            'beneficiaries': beneficiaries,
        })
    
    all_state_requests = StateRequest.query.order_by(StateRequest.created_at.desc()).all()
    admin_user = User.query.get(session['user_id'])
    document_requests = DocumentRequest.query.order_by(DocumentRequest.created_at.desc()).all()
    audit_logs = AuditLog.query.order_by(AuditLog.created_at.desc()).all()
    
    return render_template('admin_dashboard.html', 
                           pending_users=pending_users, 
                           residents=all_residents,
                           all_residents=all_residents,
                           approved_residents=approved_residents,
                           announcements=announcements,
                           beneficiary_announcements=beneficiary_announcements,
                           all_state_requests=all_state_requests,
                           document_requests=document_requests,
                           audit_logs=audit_logs,
                           admin_user=admin_user)

@app.route('/admin/verify/<int:user_id>/<string:action>')
def verify_user(user_id, action):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    user = User.query.get_or_404(user_id)
    if action == 'approve':
        user.status = 'Approved'
        flash(f'Account for {user.first_name} {user.last_name} Approved.', 'success')
    elif action == 'reject':
        user.status = 'Rejected'
        flash(f'Account for {user.first_name} {user.last_name} Rejected.', 'warning')
    else:
        flash('Choose approve or reject to process this registration.', 'danger')
        return redirect(url_for('admin_dashboard'))
    
    record_audit(f'{action.title()}d resident account for {user.username}')
    db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete-resident/<int:user_id>', methods=['POST'])
def delete_resident(user_id):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    user = User.query.get_or_404(user_id)
    record_audit(f'Deleted resident account for {user.username}')
    # Delete requests through the ORM so their review history is removed as well.
    for state_request in StateRequest.query.filter_by(user_id=user.id).all():
        db.session.delete(state_request)
    DocumentRequest.query.filter_by(user_id=user.id).delete()
    AuditLog.query.filter_by(user_id=user.id).update({'user_id': None})
    db.session.delete(user)
    db.session.commit()
    flash(f'Resident {user.first_name} {user.last_name} permanently deleted.', 'info')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/change-password/<int:user_id>', methods=['POST'])
def admin_change_password(user_id):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    new_password = request.form.get('new_password')
    user = User.query.get_or_404(user_id)
    if not new_password or len(new_password) < 8 or not new_password.isalnum():
        flash('New password must be at least 8 characters and contain letters and numbers only.', 'danger')
        return redirect(url_for('admin_dashboard'))
    
    user.password_hash = generate_password_hash(new_password)
    record_audit(f'Changed password for {user.username}')
    db.session.commit()
    flash(f'Password updated for {user.first_name} {user.last_name}.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/post-announcement', methods=['POST'])
def post_announcement():
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    title = request.form.get('title')
    category = request.form.get('category')
    description = request.form.get('description')
    content = request.form.get('content')
    if not title or not title.strip():
        flash('Enter a title for the announcement.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if len(title.strip()) > 150:
        flash('Announcement title must be 150 characters or fewer.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if category not in {'General', 'Meeting', 'Emergency', 'Health'}:
        flash('Choose a valid announcement category.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not content or not content.strip():
        flash('Enter the announcement details before publishing.', 'danger')
        return redirect(url_for('admin_dashboard'))

    new_ann = Announcement(
        title=title.strip(),
        category=category.strip(),
        description=(description or '').strip(),
        content=content.strip(),
        status='Active',
    )
    db.session.add(new_ann)
    record_audit(f'Published announcement: {title.strip()[:100]}')
    db.session.commit()
    flash('Announcement published!', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/update-announcement/<int:ann_id>', methods=['POST'])
def update_announcement(ann_id):
    if 'user_id' not in session or session.get('role') != 'Admin':
        return redirect(url_for('login'))

    announcement = Announcement.query.get_or_404(ann_id)
    title = (request.form.get('title') or '').strip()
    category = (request.form.get('category') or '').strip()
    description = (request.form.get('description') or '').strip()
    content = (request.form.get('content') or '').strip()
    status = (request.form.get('status') or announcement.status or 'Active').strip()

    if not title:
        flash('Enter a title for the announcement.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if len(title) > 150:
        flash('Announcement title must be 150 characters or fewer.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if category not in {'General', 'Meeting', 'Emergency', 'Health'}:
        flash('Choose a valid announcement category.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not content:
        flash('Enter the announcement details before saving.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if status not in {'Active', 'Inactive'}:
        flash('Choose a valid announcement status.', 'danger')
        return redirect(url_for('admin_dashboard'))

    announcement.title = title
    announcement.category = category
    announcement.description = description
    announcement.content = content
    announcement.status = status

    record_audit(f'Updated announcement: {announcement.title[:100]}')
    db.session.commit()
    flash('Announcement updated successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete-announcement/<int:ann_id>', methods=['POST'])
def delete_announcement(ann_id):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))
    
    ann = Announcement.query.get_or_404(ann_id)
    record_audit(f'Deleted announcement: {ann.title[:100]}')
    db.session.delete(ann)
    db.session.commit()
    flash('Announcement deleted.', 'info')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/post-beneficiary-announcement', methods=['POST'])
def post_beneficiary_announcement():
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))

    title = request.form.get('title')
    description = request.form.get('description')
    selected_ids = request.form.getlist('selected_residents')

    if not title or not title.strip():
        flash('Enter a title for the beneficiary notice.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if len(title.strip()) > 150:
        flash('Beneficiary notice title must be 150 characters or fewer.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not description or not description.strip():
        flash('Enter a description for the beneficiary notice.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not selected_ids:
        flash('Please select at least one resident beneficiary.', 'warning')
        return redirect(url_for('admin_dashboard'))
    selected_residents = User.query.filter(
        User.id.in_(selected_ids),
        User.role == 'Resident',
        User.status == 'Approved',
    ).all()
    if len(selected_residents) != len(set(selected_ids)):
        flash('One or more selected beneficiaries are invalid or not approved. Review the resident list and try again.', 'danger')
        return redirect(url_for('admin_dashboard'))

    ba = BeneficiaryAnnouncement(
        title=title.strip(),
        description=description.strip(),
        resident_ids=','.join(str(resident.id) for resident in selected_residents),
        status='Published',
    )
    db.session.add(ba)
    record_audit(f'Published beneficiary notice: {title.strip()[:100]}')
    db.session.commit()
    flash('Beneficiary notice published successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route(
    '/admin/update-beneficiary-announcement/<int:ba_id>',
    methods=['POST'],
    endpoint='update_beneficiary_announcement',
)
def update_beneficiary_announcement(ba_id):
    if 'user_id' not in session or session.get('role') != 'Admin':
        return redirect(url_for('login'))

    announcement = BeneficiaryAnnouncement.query.get_or_404(ba_id)
    title = (request.form.get('title') or '').strip()
    description = (request.form.get('description') or '').strip()
    raw_selected_ids = request.form.getlist('selected_residents')
    status = (request.form.get('status') or announcement.status or 'Published').strip()
    current_ids = [
        int(value) for value in announcement.resident_ids.split(',')
        if value.strip().isdigit()
    ]
    current_resident_ids = {
        resident.id for resident in User.query.filter(
            User.id.in_(current_ids),
            User.role == 'Resident',
        ).all()
    } if current_ids else set()
    missing_current_ids = [
        resident_id for resident_id in current_ids
        if resident_id not in current_resident_ids
    ]

    if not title:
        flash('Enter a title for the beneficiary notice.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if len(title) > 150:
        flash('Beneficiary notice title must be 150 characters or fewer.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not description:
        flash('Enter a description for the beneficiary notice.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if any(not value.isdigit() for value in raw_selected_ids):
        flash('Please select at least one valid resident beneficiary.', 'warning')
        return redirect(url_for('admin_dashboard'))
    if len(raw_selected_ids) != len(set(raw_selected_ids)):
        flash('A beneficiary can only be selected once.', 'danger')
        return redirect(url_for('admin_dashboard'))
    if not raw_selected_ids and not missing_current_ids:
        flash('Please select at least one valid resident beneficiary.', 'warning')
        return redirect(url_for('admin_dashboard'))
    if status not in {'Published', 'Unpublished'}:
        flash('Choose a valid beneficiary notice status.', 'danger')
        return redirect(url_for('admin_dashboard'))

    current_id_set = set(current_ids)
    selected_id_values = [int(value) for value in raw_selected_ids]
    selected_ids = set(selected_id_values)
    selected_residents = User.query.filter(
        User.id.in_(selected_ids),
        User.role == 'Resident',
    ).all()
    approved_ids = {
        resident.id for resident in selected_residents
        if resident.status == 'Approved'
    }
    if len(selected_residents) != len(selected_ids) or not selected_ids.issubset(
        approved_ids | current_id_set
    ):
        flash('One or more selected beneficiaries are invalid or not approved.', 'danger')
        return redirect(url_for('admin_dashboard'))

    announcement.title = title
    announcement.description = description
    announcement.resident_ids = ','.join(
        [str(resident_id) for resident_id in selected_id_values]
        + [str(resident_id) for resident_id in missing_current_ids]
    )
    announcement.status = status

    record_audit(f'Updated beneficiary notice: {announcement.title[:100]}')
    db.session.commit()
    flash('Beneficiary announcement updated successfully.', 'success')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/delete-beneficiary-announcement/<int:ba_id>', methods=['POST'])
def delete_beneficiary_announcement(ba_id):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))

    ba = BeneficiaryAnnouncement.query.get_or_404(ba_id)
    record_audit(f'Deleted beneficiary notice: {ba.title[:100]}')
    db.session.delete(ba)
    db.session.commit()
    flash('Beneficiary notice removed.', 'info')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/process-state-request/<int:req_id>/<string:action>', methods=['POST'])
def process_state_request(req_id, action):
    if 'user_id' not in session or session.get('role') != 'Admin':
        return redirect(url_for('login'))
    if action not in {'approve', 'reject'}:
        flash('Choose approve or reject to process this evidence.', 'danger')
        return redirect(url_for('admin_dashboard'))

    req = StateRequest.query.get_or_404(req_id)
    user = User.query.get(req.user_id)
    if user is None:
        flash('The resident associated with this request no longer exists.', 'warning')
        return redirect(url_for('admin_dashboard'))

    remarks = (request.form.get('remarks') or '').strip()
    if len(remarks) > 1000:
        flash('Review remarks must be 1,000 characters or fewer.', 'danger')
        return redirect(url_for('admin_dashboard'))

    if action == 'approve':
        selected_categories = (
            'cat_medical',
            'cat_pwd',
            'cat_senior',
            'cat_disaster',
        )
        if not any(request.form.get(category) for category in selected_categories):
            flash('Select at least one validated resident category before approving.', 'danger')
            return redirect(url_for('admin_dashboard'))

        req.status = 'Approved'
        user.cat_medical = bool(request.form.get('cat_medical'))
        user.cat_pwd = bool(request.form.get('cat_pwd'))
        user.cat_senior = bool(request.form.get('cat_senior'))
        user.cat_disaster = bool(request.form.get('cat_disaster'))
    else:
        if not remarks:
            flash('Provide a reason before rejecting state verification evidence.', 'danger')
            return redirect(url_for('admin_dashboard'))
        req.status = 'Rejected'

    db.session.add(StateRequestReview(
        state_request=req,
        admin_user_id=session['user_id'],
        status=req.status,
        remarks=remarks or None,
    ))
    record_audit(f'{req.status} state request #{req.id} for {user.username}')
    db.session.commit()
    flash(
        f'State verification request #{req.id} {req.status.lower()} successfully.',
        'success',
    )
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/update-resident-categories/<int:user_id>', methods=['POST'])
def update_resident_categories(user_id):
    if 'user_id' not in session or session['role'] != 'Admin':
        return redirect(url_for('login'))

    user = User.query.get_or_404(user_id)
    user.cat_medical = bool(request.form.get('cat_medical'))
    user.cat_pwd = bool(request.form.get('cat_pwd'))
    user.cat_senior = bool(request.form.get('cat_senior'))
    user.cat_disaster = bool(request.form.get('cat_disaster'))
    
    record_audit(f'Updated resident categories for {user.username}')
    db.session.commit()
    flash(f'Categories updated for {user.first_name} {user.last_name}.', 'info')
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/document-request/<int:request_id>/status', methods=['POST'])
def update_document_request_status(request_id):
    if 'user_id' not in session or session.get('role') != 'Admin':
        flash('Administrator access is required to update document requests.', 'warning')
        return redirect(url_for('login'))

    document_request = DocumentRequest.query.get_or_404(request_id)
    status = (request.form.get('status') or '').strip()
    if status not in DOCUMENT_REQUEST_STATUSES:
        flash('Select a valid request status before saving.', 'danger')
        return redirect(url_for('admin_dashboard'))

    document_request.status = status
    record_audit(
        f'Changed document request {document_request.reference_number} status to {status}'
    )
    db.session.commit()
    flash(f'Request {document_request.reference_number} updated to {status}.', 'success')
    return redirect(url_for('admin_dashboard'))

# DEFAULT ADMIN CREATION
with app.app_context():
    db.create_all()
    migrate_existing_user_addresses()
    migrate_existing_announcements()
    migrate_existing_beneficiary_announcements()
    migrate_existing_state_evidence_files()
    if not User.query.filter_by(username='adminaccount').first():
        admin = User(
            first_name='System',
            middle_name='N/A',
            last_name='Admin',
            suffix='',
            dob='01/01/1990',
            gender='Other',
            purok_address='Central Hall',
            phone_number='09123456789',
            email_address='admin@barangay.gov.ph',
            religion='N/A',
            city_municipality='Valencia',
            state_province='Bukidnon',
            postal_code='8709',
            username='adminaccount',
            password_hash=generate_password_hash('adminpass123'),
            role='Admin',
            status='Approved'
        )
        db.session.add(admin)
        db.session.commit()

if __name__ == '__main__':
    app.run(debug=True, use_reloader=False)