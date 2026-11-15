from datetime import datetime, date
from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    role = db.Column(db.String(40), default='pharmacist')  # 'admin', 'pharmacist', 'inventory_manager'
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    stock_movements = db.relationship('StockMovement', backref='user', lazy=True)
    staff_actions = db.relationship('StaffAction', backref='user', lazy=True)
    acknowledged_notifications = db.relationship('Notification', backref='acknowledged_user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self):
        return self.role == 'admin'

    def __repr__(self):
        return f'<User {self.username} ({self.role})>'


class StorageLocation(db.Model):
    __tablename__ = 'storage_locations'

    id = db.Column(db.Integer, primary_key=True)
    room = db.Column(db.String(80), nullable=False)
    rack = db.Column(db.String(50), nullable=False)
    shelf = db.Column(db.String(50), nullable=False)
    code = db.Column(db.String(60), unique=True, nullable=False, index=True)
    description = db.Column(db.String(255), nullable=True)
    capacity = db.Column(db.Integer, default=50)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # Relationships
    batches = db.relationship('Batch', backref='location', lazy=True)

    @property
    def display_name(self):
        return f"{self.room} → Rack {self.rack} → Shelf {self.shelf}"

    @property
    def short_code(self):
        return self.code or f"R-{self.rack}/S-{self.shelf}"

    @property
    def batch_count(self):
        return len([b for b in self.batches if b.quantity > 0 and b.status == 'active'])

    @property
    def total_units(self):
        return sum(b.quantity for b in self.batches if b.status == 'active')

    def to_dict(self):
        return {
            'id': self.id,
            'room': self.room,
            'rack': self.rack,
            'shelf': self.shelf,
            'code': self.code,
            'display_name': self.display_name,
            'capacity': self.capacity,
            'current_batches': self.batch_count,
            'total_units': self.total_units
        }

    def __repr__(self):
        return f'<StorageLocation {self.code}>'


class Medicine(db.Model):
    __tablename__ = 'medicines'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False, index=True)
    generic_name = db.Column(db.String(150), nullable=True, index=True)
    category = db.Column(db.String(80), nullable=False, index=True)
    manufacturer = db.Column(db.String(120), nullable=False)
    dosage_form = db.Column(db.String(60), nullable=True, default='Tablet')  # Tablet, Capsule, Syrup, Injection, Ointment
    strength = db.Column(db.String(60), nullable=True)     # e.g., '500 mg', '250 mg/5ml'
    unit = db.Column(db.String(40), default='Strips')      # Strips, Bottles, Vials, Boxes
    reorder_level = db.Column(db.Integer, default=20)
    description = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    batches = db.relationship('Batch', backref='medicine', lazy=True, cascade='all, delete-orphan')

    @property
    def total_stock(self):
        return sum(b.quantity for b in self.batches if b.status == 'active' and not b.is_expired)

    @property
    def all_stock_including_expired(self):
        return sum(b.quantity for b in self.batches if b.status != 'disposed')

    @property
    def is_low_stock(self):
        return self.total_stock <= self.reorder_level

    @property
    def active_batches(self):
        return [b for b in self.batches if b.status == 'active' and b.quantity > 0]

    @property
    def usable_batches_fefo(self):
        """Active batches with stock that are not expired, ordered by earliest expiry date."""
        today = date.today()
        valid = [b for b in self.batches if b.status == 'active' and b.quantity > 0 and b.expiry_date >= today]
        return sorted(valid, key=lambda b: b.expiry_date)

    @property
    def expired_batches_count(self):
        today = date.today()
        return len([b for b in self.batches if b.quantity > 0 and b.expiry_date < today and b.status != 'disposed'])

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'generic_name': self.generic_name,
            'category': self.category,
            'manufacturer': self.manufacturer,
            'dosage_form': self.dosage_form,
            'strength': self.strength,
            'unit': self.unit,
            'reorder_level': self.reorder_level,
            'total_stock': self.total_stock,
            'is_low_stock': self.is_low_stock,
            'batches_count': len(self.batches)
        }

    def __repr__(self):
        return f'<Medicine {self.name}>'


class Batch(db.Model):
    __tablename__ = 'batches'

    id = db.Column(db.Integer, primary_key=True)
    medicine_id = db.Column(db.Integer, db.ForeignKey('medicines.id'), nullable=False, index=True)
    batch_number = db.Column(db.String(80), nullable=False, index=True)
    quantity = db.Column(db.Integer, nullable=False, default=0)
    initial_quantity = db.Column(db.Integer, nullable=False, default=0)
    purchase_price = db.Column(db.Numeric(10, 2), default=0.00)
    selling_price = db.Column(db.Numeric(10, 2), default=0.00)
    manufacturing_date = db.Column(db.Date, nullable=False)
    expiry_date = db.Column(db.Date, nullable=False, index=True)
    location_id = db.Column(db.Integer, db.ForeignKey('storage_locations.id'), nullable=False, index=True)
    status = db.Column(db.String(30), default='active')  # 'active', 'quarantined', 'disposed', 'depleted'
    notes = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    movements = db.relationship('StockMovement', backref='batch', lazy=True, cascade='all, delete-orphan')
    notifications = db.relationship('Notification', backref='batch', lazy=True, cascade='all, delete-orphan')

    @property
    def days_remaining(self):
        today = date.today()
        return (self.expiry_date - today).days

    @property
    def is_expired(self):
        return self.days_remaining < 0

    @property
    def expiry_status(self):
        """
        Colour-coded expiry calculation:
        - RED: Already expired (days_remaining < 0)
        - YELLOW: Expiring within 4 months (0 <= days_remaining <= 120)
        - AMBER: Expiring within 4–6 months (121 <= days_remaining <= 180)
        - GREEN: More than 6 months remaining (days_remaining > 180)
        """
        days = self.days_remaining
        if days < 0:
            return 'red'
        elif days <= 120:
            return 'yellow'
        elif days <= 180:
            return 'amber'
        else:
            return 'green'

    @property
    def expiry_badge_class(self):
        status = self.expiry_status
        mapping = {
            'red': 'badge-danger-expiry',
            'yellow': 'badge-warning-expiry',
            'amber': 'badge-amber-expiry',
            'green': 'badge-success-expiry'
        }
        return mapping.get(status, 'badge-secondary')

    @property
    def expiry_label(self):
        status = self.expiry_status
        days = self.days_remaining
        if status == 'red':
            return f'Expired ({abs(days)}d ago)'
        elif status == 'yellow':
            return f'Critical ({days}d / <4mo)'
        elif status == 'amber':
            return f'Near Expiry ({days}d / 4-6mo)'
        else:
            return f'Good ({days}d / >6mo)'

    @property
    def can_be_issued(self):
        """Strict safety check: Prevents expired or quarantined batches from being issued."""
        return self.status == 'active' and not self.is_expired and self.quantity > 0

    @property
    def location_exact_display(self):
        if self.location:
            return f"{self.location.room} | Rack {self.location.rack} | Shelf {self.location.shelf} ({self.location.code})"
        return "Unknown Location"

    def to_dict(self):
        return {
            'id': self.id,
            'medicine_id': self.medicine_id,
            'medicine_name': self.medicine.name if self.medicine else 'Unknown',
            'batch_number': self.batch_number,
            'quantity': self.quantity,
            'initial_quantity': self.initial_quantity,
            'purchase_price': float(self.purchase_price) if self.purchase_price else 0.0,
            'selling_price': float(self.selling_price) if self.selling_price else 0.0,
            'manufacturing_date': self.manufacturing_date.strftime('%Y-%m-%d'),
            'expiry_date': self.expiry_date.strftime('%Y-%m-%d'),
            'days_remaining': self.days_remaining,
            'expiry_status': self.expiry_status,
            'expiry_label': self.expiry_label,
            'status': self.status,
            'location_display': self.location_exact_display,
            'location_id': self.location_id
        }

    def __repr__(self):
        return f'<Batch {self.batch_number} - Med {self.medicine_id}>'


class StockMovement(db.Model):
    __tablename__ = 'stock_movements'

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=False, index=True)
    movement_type = db.Column(db.String(40), nullable=False)  # 'received', 'issued', 'transferred', 'adjusted', 'disposed'
    quantity = db.Column(db.Integer, nullable=False)
    from_location_id = db.Column(db.Integer, db.ForeignKey('storage_locations.id'), nullable=True)
    to_location_id = db.Column(db.Integer, db.ForeignKey('storage_locations.id'), nullable=True)
    reference_no = db.Column(db.String(100), nullable=True, index=True)  # Invoice / Prescription / Disposal auth
    reason = db.Column(db.String(255), nullable=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    # Relationships for locations
    from_location = db.relationship('StorageLocation', foreign_keys=[from_location_id])
    to_location = db.relationship('StorageLocation', foreign_keys=[to_location_id])

    @property
    def movement_badge_class(self):
        mapping = {
            'received': 'bg-success',
            'issued': 'bg-primary',
            'transferred': 'bg-info text-dark',
            'adjusted': 'bg-warning text-dark',
            'disposed': 'bg-danger'
        }
        return mapping.get(self.movement_type, 'bg-secondary')

    def to_dict(self):
        return {
            'id': self.id,
            'batch_id': self.batch_id,
            'batch_number': self.batch.batch_number if self.batch else 'N/A',
            'medicine_name': self.batch.medicine.name if (self.batch and self.batch.medicine) else 'N/A',
            'movement_type': self.movement_type,
            'quantity': self.quantity,
            'from_location': self.from_location.display_name if self.from_location else None,
            'to_location': self.to_location.display_name if self.to_location else None,
            'reference_no': self.reference_no,
            'reason': self.reason,
            'user': self.user.full_name if self.user else 'System',
            'timestamp': self.timestamp.strftime('%Y-%m-%d %H:%M:%S')
        }

    def __repr__(self):
        return f'<StockMovement {self.movement_type} {self.quantity} of Batch {self.batch_id}>'


class Notification(db.Model):
    __tablename__ = 'notifications'

    id = db.Column(db.Integer, primary_key=True)
    batch_id = db.Column(db.Integer, db.ForeignKey('batches.id'), nullable=True, index=True)
    notification_type = db.Column(db.String(50), nullable=False)  # 'expired', 'near_expiry_yellow', 'near_expiry_amber', 'slow_moving', 'low_stock'
    severity = db.Column(db.String(30), default='warning')       # 'critical', 'warning', 'info'
    title = db.Column(db.String(200), nullable=False)
    message = db.Column(db.Text, nullable=False)
    is_acknowledged = db.Column(db.Boolean, default=False, index=True)
    acknowledged_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    acknowledged_at = db.Column(db.DateTime, nullable=True)
    action_taken = db.Column(db.String(255), nullable=True)     # 'Quarantined', 'Disposed', 'Supplier Return Initiated', etc.
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    @property
    def severity_badge_class(self):
        mapping = {
            'critical': 'badge-danger-expiry',
            'warning': 'badge-warning-expiry',
            'info': 'badge-info-custom'
        }
        return mapping.get(self.severity, 'badge-secondary')

    def to_dict(self):
        return {
            'id': self.id,
            'batch_id': self.batch_id,
            'notification_type': self.notification_type,
            'severity': self.severity,
            'title': self.title,
            'message': self.message,
            'is_acknowledged': self.is_acknowledged,
            'acknowledged_by': self.acknowledged_user.full_name if self.acknowledged_user else None,
            'acknowledged_at': self.acknowledged_at.strftime('%Y-%m-%d %H:%M') if self.acknowledged_at else None,
            'action_taken': self.action_taken,
            'created_at': self.created_at.strftime('%Y-%m-%d %H:%M')
        }

    def __repr__(self):
        return f'<Notification {self.title}>'


class StaffAction(db.Model):
    __tablename__ = 'staff_actions'

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    action_type = db.Column(db.String(60), nullable=False)  # 'ADD_MEDICINE', 'ISSUE_STOCK', 'TRANSFER_RACK', 'ACKNOWLEDGE_ALERT', etc.
    target_type = db.Column(db.String(60), nullable=True)   # 'Medicine', 'Batch', 'StorageLocation', 'Notification'
    target_id = db.Column(db.Integer, nullable=True)
    details = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)

    def __repr__(self):
        return f'<StaffAction {self.action_type} by User {self.user_id}>'
