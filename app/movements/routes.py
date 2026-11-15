from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, StockMovement, Batch, Medicine, StorageLocation, StaffAction
from app.services.fefo_service import get_fefo_recommendations, execute_fefo_dispense, FEFOException

movements_bp = Blueprint('movements', __name__)

@movements_bp.route('/')
@login_required
def list_movements():
    m_type = request.args.get('type', '').strip()
    search = request.args.get('search', '').strip()

    query = StockMovement.query

    if m_type:
        query = query.filter_by(movement_type=m_type)

    if search:
        query = query.join(StockMovement.batch).join(Batch.medicine).filter(
            (StockMovement.reference_no.ilike(f'%{search}%')) |
            (Batch.batch_number.ilike(f'%{search}%')) |
            (Medicine.name.ilike(f'%{search}%'))
        )

    movements = query.order_by(StockMovement.timestamp.desc()).limit(150).all()

    return render_template(
        'movements/list.html',
        movements=movements,
        selected_type=m_type,
        search=search
    )


@movements_bp.route('/issue', methods=['GET', 'POST'])
@login_required
def issue_stock():
    medicines = Medicine.query.order_by(Medicine.name.asc()).all()
    selected_med_id = request.args.get('medicine_id', type=int)
    requested_qty = request.args.get('qty', default=1, type=int)

    fefo_preview = None
    if selected_med_id:
        try:
            fefo_preview = get_fefo_recommendations(selected_med_id, requested_qty)
        except Exception as e:
            flash(f"Error calculating FEFO recommendation: {str(e)}", "warning")

    if request.method == 'POST':
        med_id = int(request.form.get('medicine_id'))
        qty = int(request.form.get('quantity', 0))
        ref_no = request.form.get('reference_no', '').strip()
        reason = request.form.get('reason', '').strip()

        try:
            result = execute_fefo_dispense(
                medicine_id=med_id,
                requested_qty=qty,
                user_id=current_user.id,
                reference_no=ref_no,
                reason=reason
            )
            flash(
                f"Successfully dispensed {result['total_dispensed']} units of {result['medicine_name']} via FEFO protocol.",
                "success"
            )
            return redirect(url_for('movements.list_movements'))
        except FEFOException as e:
            flash(f"Dispensing Error: {str(e)}", "danger")
            return redirect(url_for('movements.issue_stock', medicine_id=med_id, qty=qty))

    return render_template(
        'movements/issue.html',
        medicines=medicines,
        selected_med_id=selected_med_id,
        requested_qty=requested_qty,
        fefo_preview=fefo_preview
    )


@movements_bp.route('/dispose', methods=['GET', 'POST'])
@login_required
def dispose_stock():
    # Only allow expired or quarantined batches with quantity > 0
    batches = Batch.query.filter(Batch.quantity > 0).all()
    prefill_batch_id = request.args.get('batch_id', type=int)

    if request.method == 'POST':
        batch_id = int(request.form.get('batch_id'))
        quantity = int(request.form.get('quantity', 0))
        reason = request.form.get('reason', 'Expired / Damaged Disposal').strip()
        ref_no = request.form.get('reference_no', '').strip()

        batch = Batch.query.get_or_404(batch_id)

        if quantity <= 0 or quantity > batch.quantity:
            flash(f"Disposal quantity must be between 1 and {batch.quantity}.", "danger")
            return redirect(url_for('movements.dispose_stock', batch_id=batch_id))

        batch.quantity -= quantity
        if batch.quantity == 0:
            batch.status = 'disposed'

        movement = StockMovement(
            batch_id=batch.id,
            movement_type='disposed',
            quantity=quantity,
            from_location_id=batch.location_id,
            to_location_id=None,
            reference_no=ref_no or f"DISP-WASTE-{datetime.utcnow().strftime('%Y%m%d%H%M')}",
            reason=reason,
            user_id=current_user.id
        )
        db.session.add(movement)

        action = StaffAction(
            user_id=current_user.id,
            action_type='STOCK_DISPOSE',
            target_type='Batch',
            target_id=batch.id,
            details=f"Disposed {quantity} units of Batch #{batch.batch_number} ({batch.medicine.name}). Reason: {reason}"
        )
        db.session.add(action)
        db.session.commit()

        flash(f"Disposed {quantity} units of Batch #{batch.batch_number}. Inventory updated.", "warning")
        return redirect(url_for('movements.list_movements'))

    return render_template(
        'movements/dispose.html',
        batches=batches,
        prefill_batch_id=prefill_batch_id
    )
