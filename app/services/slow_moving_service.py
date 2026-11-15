from datetime import date, datetime, timedelta
from app.models import db, Batch, Medicine, StockMovement, StorageLocation

def detect_slow_moving_stock(inactivity_days=60):
    """
    Identifies medicines and batches with no stock movement for a given number of days.
    Highlights items with high quantity and nearing expiry.
    """
    cutoff_date = datetime.utcnow() - timedelta(days=inactivity_days)
    today = date.today()

    # Query active batches with positive quantity
    active_batches = Batch.query.filter(Batch.status == 'active', Batch.quantity > 0).all()
    slow_moving_items = []

    for batch in active_batches:
        # Find the most recent stock movement for this batch
        last_movement = StockMovement.query.filter_by(batch_id=batch.id)\
            .order_by(StockMovement.timestamp.desc()).first()

        last_movement_date = last_movement.timestamp if last_movement else batch.created_at
        days_inactive = (datetime.utcnow() - last_movement_date).days

        if days_inactive >= inactivity_days:
            days_to_expiry = (batch.expiry_date - today).days

            # Determine risk tier
            # High Risk: Slow-moving AND expiring within 180 days (Amber/Yellow/Red)
            # Medium Risk: Slow-moving with quantity > 50 units
            # Normal Slow: Inactive but ample shelf life
            if days_to_expiry <= 120:
                risk_level = 'CRITICAL'
                risk_class = 'danger'
                recommendation = 'Urgent: Apply heavy clearance discount or emergency transfer to high-volume department.'
            elif days_to_expiry <= 180:
                risk_level = 'HIGH'
                risk_class = 'warning'
                recommendation = 'Priority: Rotate stock to front dispensaries and offer promotional bundling.'
            elif batch.quantity >= 50:
                risk_level = 'MEDIUM'
                risk_class = 'info'
                recommendation = 'Monitor: Evaluate purchasing order reduction for upcoming cycles.'
            else:
                risk_level = 'LOW'
                risk_class = 'secondary'
                recommendation = 'Maintain under regular observation.'

            slow_moving_items.append({
                'batch_id': batch.id,
                'batch_number': batch.batch_number,
                'medicine_id': batch.medicine_id,
                'medicine_name': batch.medicine.name if batch.medicine else 'Unknown',
                'category': batch.medicine.category if batch.medicine else 'N/A',
                'quantity': batch.quantity,
                'unit': batch.medicine.unit if batch.medicine else 'Units',
                'location': batch.location_exact_display,
                'expiry_date': batch.expiry_date.strftime('%Y-%m-%d'),
                'days_to_expiry': days_to_expiry,
                'days_inactive': days_inactive,
                'last_movement_type': last_movement.movement_type if last_movement else 'Created (Initial)',
                'last_movement_date': last_movement_date.strftime('%Y-%m-%d'),
                'risk_level': risk_level,
                'risk_class': risk_class,
                'recommendation': recommendation,
                'estimated_value': float(batch.purchase_price * batch.quantity) if batch.purchase_price else 0.0
            })

    # Sort items: critical and high risk first, then highest quantity
    slow_moving_items.sort(
        key=lambda x: (
            0 if x['risk_level'] == 'CRITICAL' else 1 if x['risk_level'] == 'HIGH' else 2,
            -x['quantity']
        )
    )

    return slow_moving_items


def get_slow_moving_summary(inactivity_days=60):
    items = detect_slow_moving_stock(inactivity_days)
    critical_count = sum(1 for item in items if item['risk_level'] == 'CRITICAL')
    high_count = sum(1 for item in items if item['risk_level'] == 'HIGH')
    total_value_locked = sum(item['estimated_value'] for item in items)
    total_units_locked = sum(item['quantity'] for item in items)

    return {
        'total_items': len(items),
        'critical_count': critical_count,
        'high_count': high_count,
        'total_units_locked': total_units_locked,
        'total_value_locked': round(total_value_locked, 2),
        'slow_items': items,
        'items': items
    }
