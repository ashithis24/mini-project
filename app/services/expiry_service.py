from datetime import date, datetime, timedelta
from app.models import db, Batch, Notification, Medicine, StorageLocation, StaffAction

def calculate_expiry_status(expiry_date, yellow_days=120, amber_days=180):
    """
    Returns:
        dict: {
            'status': 'red'|'yellow'|'amber'|'green',
            'days_remaining': int,
            'label': str,
            'color': str
        }
    """
    today = date.today()
    days = (expiry_date - today).days

    if days < 0:
        return {
            'status': 'red',
            'days_remaining': days,
            'label': f'Expired ({abs(days)} days ago)',
            'color': '#dc3545',
            'severity': 'critical'
        }
    elif days <= yellow_days:
        return {
            'status': 'yellow',
            'days_remaining': days,
            'label': f'Expiring in {days} days (Within 4 Months)',
            'color': '#ffc107',
            'severity': 'warning'
        }
    elif days <= amber_days:
        return {
            'status': 'amber',
            'days_remaining': days,
            'label': f'Expiring in {days} days (4-6 Months)',
            'color': '#fd7e14',
            'severity': 'warning'
        }
    else:
        return {
            'status': 'green',
            'days_remaining': days,
            'label': f'Good ({days} days remaining / > 6 Months)',
            'color': '#198754',
            'severity': 'info'
        }


def run_daily_expiry_check(user_id=None):
    """
    Scans all active batches and updates/creates notifications for expired and near-expiry stock.
    Includes exact physical storage location in each notification.
    """
    today = date.today()
    batches = Batch.query.filter(Batch.status.in_(['active', 'quarantined'])).all()
    created_count = 0

    for batch in batches:
        days = (batch.expiry_date - today).days
        med_name = batch.medicine.name if batch.medicine else 'Unknown Medicine'
        loc_str = batch.location_exact_display

        # 1. Already Expired
        if days < 0 and batch.quantity > 0:
            existing = Notification.query.filter_by(
                batch_id=batch.id,
                notification_type='expired',
                is_acknowledged=False
            ).first()

            if not existing:
                notif = Notification(
                    batch_id=batch.id,
                    notification_type='expired',
                    severity='critical',
                    title=f'EXPIRED: {med_name} (Batch #{batch.batch_number})',
                    message=(
                        f'Batch #{batch.batch_number} of {med_name} with quantity {batch.quantity} '
                        f'expired {abs(days)} day(s) ago on {batch.expiry_date.strftime("%Y-%m-%d")}. '
                        f'Location: {loc_str}. '
                        f'Immediate quarantine or disposal required. Issuance has been locked.'
                    )
                )
                db.session.add(notif)
                created_count += 1

        # 2. Critical: Expiring within 4 months (120 days)
        elif 0 <= days <= 120 and batch.quantity > 0:
            existing = Notification.query.filter_by(
                batch_id=batch.id,
                notification_type='near_expiry_yellow',
                is_acknowledged=False
            ).first()

            if not existing:
                notif = Notification(
                    batch_id=batch.id,
                    notification_type='near_expiry_yellow',
                    severity='warning',
                    title=f'CRITICAL EXPIRY (<4 Mo): {med_name} (Batch #{batch.batch_number})',
                    message=(
                        f'Batch #{batch.batch_number} of {med_name} has {days} days left until expiry '
                        f'({batch.expiry_date.strftime("%Y-%m-%d")}). Current stock: {batch.quantity} units. '
                        f'Stored at: {loc_str}. FEFO priority dispensing recommended.'
                    )
                )
                db.session.add(notif)
                created_count += 1

        # 3. Warning: Expiring within 4-6 months (121 to 180 days)
        elif 121 <= days <= 180 and batch.quantity > 0:
            existing = Notification.query.filter_by(
                batch_id=batch.id,
                notification_type='near_expiry_amber',
                is_acknowledged=False
            ).first()

            if not existing:
                notif = Notification(
                    batch_id=batch.id,
                    notification_type='near_expiry_amber',
                    severity='warning',
                    title=f'EXPIRY WATCH (4-6 Mo): {med_name} (Batch #{batch.batch_number})',
                    message=(
                        f'Batch #{batch.batch_number} of {med_name} will expire in {days} days '
                        f'({batch.expiry_date.strftime("%Y-%m-%d")}). Stock: {batch.quantity} units. '
                        f'Located at: {loc_str}. Plan inventory utilization.'
                    )
                )
                db.session.add(notif)
                created_count += 1

    db.session.commit()
    return created_count


def get_expiry_summary():
    """
    Returns counts and percentages for RED, YELLOW, AMBER, GREEN batches.
    """
    today = date.today()
    batches = Batch.query.filter(Batch.status.in_(['active', 'quarantined'])).all()

    red_count = 0
    yellow_count = 0
    amber_count = 0
    green_count = 0

    red_qty = 0
    yellow_qty = 0
    amber_qty = 0
    green_qty = 0

    for b in batches:
        days = (b.expiry_date - today).days
        if days < 0:
            red_count += 1
            red_qty += b.quantity
        elif days <= 120:
            yellow_count += 1
            yellow_qty += b.quantity
        elif days <= 180:
            amber_count += 1
            amber_qty += b.quantity
        else:
            green_count += 1
            green_qty += b.quantity

    total_batches = len(batches) or 1

    return {
        'counts': {
            'red': red_count,
            'yellow': yellow_count,
            'amber': amber_count,
            'green': green_count,
            'total': len(batches)
        },
        'quantities': {
            'red': red_qty,
            'yellow': yellow_qty,
            'amber': amber_qty,
            'green': green_qty,
            'total': red_qty + yellow_qty + amber_qty + green_qty
        },
        'percentages': {
            'red': round((red_count / total_batches) * 100, 1),
            'yellow': round((yellow_count / total_batches) * 100, 1),
            'amber': round((amber_count / total_batches) * 100, 1),
            'green': round((green_count / total_batches) * 100, 1),
        }
    }
