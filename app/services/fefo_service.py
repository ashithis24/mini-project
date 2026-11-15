from datetime import date, datetime
from app.models import db, Batch, Medicine, StockMovement, StaffAction

class FEFOException(Exception):
    pass

def get_fefo_recommendations(medicine_id, requested_qty=None):
    """
    Returns batches ordered by First Expiry, First Out (FEFO).
    Strictly filters out expired batches or batches marked as quarantined/depleted.
    """
    today = date.today()
    medicine = Medicine.query.get(medicine_id)
    if not medicine:
        raise FEFOException(f"Medicine with ID {medicine_id} not found.")

    # All batches for this medicine
    all_batches = Batch.query.filter_by(medicine_id=medicine_id).all()
    
    # Filter usable vs expired/quarantined
    usable_batches = []
    blocked_batches = []

    for b in all_batches:
        if b.is_expired or b.status in ['quarantined', 'disposed']:
            blocked_batches.append({
                'batch_id': b.id,
                'batch_number': b.batch_number,
                'quantity': b.quantity,
                'expiry_date': b.expiry_date.strftime('%Y-%m-%d'),
                'days_remaining': b.days_remaining,
                'status': b.status,
                'location': b.location_exact_display,
                'block_reason': 'Already Expired' if b.is_expired else f'Status is {b.status.capitalize()}'
            })
        elif b.quantity > 0 and b.status == 'active':
            usable_batches.append(b)

    # Sort usable batches: earliest expiry date first (FEFO)
    usable_batches.sort(key=lambda b: (b.expiry_date, b.id))

    allocation_plan = []
    remaining_needed = requested_qty if requested_qty is not None else 0
    total_usable_stock = sum(b.quantity for b in usable_batches)

    for idx, b in enumerate(usable_batches):
        take_qty = 0
        if requested_qty is not None and remaining_needed > 0:
            take_qty = min(remaining_needed, b.quantity)
            remaining_needed -= take_qty

        allocation_plan.append({
            'priority': idx + 1,
            'batch_id': b.id,
            'batch_number': b.batch_number,
            'current_stock': b.quantity,
            'take_qty': take_qty,
            'remaining_after': b.quantity - take_qty,
            'expiry_date': b.expiry_date.strftime('%Y-%m-%d'),
            'days_remaining': b.days_remaining,
            'expiry_status': b.expiry_status,
            'expiry_label': b.expiry_label,
            'location_display': b.location_exact_display,
            'location_id': b.location_id
        })

    is_sufficient = True
    if requested_qty is not None and remaining_needed > 0:
        is_sufficient = False

    return {
        'medicine_id': medicine.id,
        'medicine_name': medicine.name,
        'dosage_form': medicine.dosage_form,
        'strength': medicine.strength,
        'unit': medicine.unit,
        'requested_qty': requested_qty,
        'total_usable_stock': total_usable_stock,
        'is_sufficient': is_sufficient,
        'unfulfilled_qty': remaining_needed if requested_qty is not None else 0,
        'allocation_plan': allocation_plan,
        'blocked_batches': blocked_batches
    }


def execute_fefo_dispense(medicine_id, requested_qty, user_id, reference_no=None, reason=None):
    """
    Executes a stock issue / dispensing transaction using the FEFO order.
    Deducts inventory and writes transaction records to StockMovement.
    """
    if requested_qty <= 0:
        raise FEFOException("Dispense quantity must be greater than zero.")

    plan = get_fefo_recommendations(medicine_id, requested_qty)

    if not plan['is_sufficient']:
        raise FEFOException(
            f"Insufficient usable stock for {plan['medicine_name']}. "
            f"Requested: {requested_qty}, Usable Stock Available: {plan['total_usable_stock']}."
        )

    dispensed_records = []
    today = date.today()

    for item in plan['allocation_plan']:
        if item['take_qty'] > 0:
            batch = Batch.query.get(item['batch_id'])
            if not batch:
                raise FEFOException(f"Batch {item['batch_id']} not found during execution.")

            if batch.is_expired or batch.status != 'active':
                raise FEFOException(
                    f"Safety Violation: Batch {batch.batch_number} is no longer eligible for dispensing."
                )

            # Deduct stock
            batch.quantity -= item['take_qty']
            if batch.quantity == 0:
                batch.status = 'depleted'

            # Record movement
            movement = StockMovement(
                batch_id=batch.id,
                movement_type='issued',
                quantity=item['take_qty'],
                from_location_id=batch.location_id,
                to_location_id=None,
                reference_no=reference_no or f"DISP-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}",
                reason=reason or f"Prescription dispense / Stock issue via FEFO",
                user_id=user_id,
                timestamp=datetime.utcnow()
            )
            db.session.add(movement)

            # Audit action
            action = StaffAction(
                user_id=user_id,
                action_type='STOCK_ISSUE_FEFO',
                target_type='Batch',
                target_id=batch.id,
                details=f"Dispensed {item['take_qty']} units from Batch {batch.batch_number} at {batch.location_exact_display}."
            )
            db.session.add(action)

            dispensed_records.append({
                'batch_number': batch.batch_number,
                'quantity_dispensed': item['take_qty'],
                'remaining_quantity': batch.quantity,
                'expiry_date': batch.expiry_date.strftime('%Y-%m-%d'),
                'location': batch.location_exact_display
            })

    db.session.commit()
    return {
        'success': True,
        'medicine_name': plan['medicine_name'],
        'total_dispensed': requested_qty,
        'reference_no': reference_no,
        'allocations': dispensed_records
    }
