from datetime import date, datetime, timedelta
from flask import Blueprint, render_template, jsonify
from flask_login import login_required, current_user
from app.models import db, Medicine, Batch, StorageLocation, StockMovement, Notification
from app.services.expiry_service import get_expiry_summary, run_daily_expiry_check
from app.services.slow_moving_service import get_slow_moving_summary

dashboard_bp = Blueprint('dashboard', __name__)

@dashboard_bp.route('/')
@login_required
def index():
    today = date.today()

    # Total counts
    total_medicines = Medicine.query.count()
    active_batches = Batch.query.filter(Batch.status.in_(['active', 'quarantined'])).all()
    total_batches = len(active_batches)
    total_stock_units = sum(b.quantity for b in active_batches if b.status == 'active' and not b.is_expired)

    # Expiry Metrics
    expiry_stats = get_expiry_summary()

    # Low Stock Items
    all_medicines = Medicine.query.all()
    low_stock_medicines = [m for m in all_medicines if m.is_low_stock]
    low_stock_count = len(low_stock_medicines)

    # Slow Moving Stock (60 days)
    slow_moving_stats = get_slow_moving_summary(inactivity_days=60)

    # Urgent Expired / Critical Batches for Notification Table
    critical_batches = Batch.query.filter(
        Batch.status.in_(['active', 'quarantined']),
        Batch.quantity > 0,
        Batch.expiry_date <= today + timedelta(days=120)
    ).order_by(Batch.expiry_date.asc()).limit(8).all()

    # Recent Movements
    recent_movements = StockMovement.query.order_by(StockMovement.timestamp.desc()).limit(7).all()

    # Unacknowledged notifications count
    unread_notifications = Notification.query.filter_by(is_acknowledged=False).count()

    # Categories breakdown for charts
    categories = db.session.query(
        Medicine.category, db.func.count(Medicine.id)
    ).group_by(Medicine.category).all()
    category_labels = [c[0] for c in categories]
    category_counts = [c[1] for c in categories]

    return render_template(
        'dashboard/index.html',
        total_medicines=total_medicines,
        total_batches=total_batches,
        total_stock_units=total_stock_units,
        expiry_stats=expiry_stats,
        low_stock_count=low_stock_count,
        slow_moving_count=slow_moving_stats['total_items'],
        slow_moving_critical=slow_moving_stats['critical_count'],
        unread_notifications=unread_notifications,
        critical_batches=critical_batches,
        recent_movements=recent_movements,
        category_labels=category_labels,
        category_counts=category_counts,
        low_stock_medicines=low_stock_medicines[:5]
    )
