from datetime import datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, StorageLocation, Batch, StockMovement, StaffAction
from app.services.qr_service import generate_qr_base64, get_location_qr_payload

locations_bp = Blueprint('locations', __name__)

@locations_bp.route('/')
@login_required
def list_locations():
    locations = StorageLocation.query.order_by(StorageLocation.room.asc(), StorageLocation.rack.asc()).all()
    location_qrs = {loc.id: generate_qr_base64(get_location_qr_payload(loc)) for loc in locations}

    return render_template(
        'locations/list.html',
        locations=locations,
        location_qrs=location_qrs
    )


@locations_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_location():
    if request.method == 'POST':
        room = request.form.get('room', '').strip()
        rack = request.form.get('rack', '').strip()
        shelf = request.form.get('shelf', '').strip()
        code = request.form.get('code', '').strip().upper()
        description = request.form.get('description', '').strip()
        capacity = int(request.form.get('capacity', 50))

        if not room or not rack or not shelf:
            flash('Room, Rack, and Shelf are required.', 'danger')
            return render_template('locations/form.html', is_edit=False, location=None)

        if not code:
            code = f"{room[:3].upper()}-{rack.replace(' ', '')}-{shelf.replace(' ', '')}"

        # Check unique code
        existing = StorageLocation.query.filter_by(code=code).first()
        if existing:
            flash(f'A storage location with code "{code}" already exists.', 'warning')
            return render_template('locations/form.html', is_edit=False, location=None)

        loc = StorageLocation(
            room=room,
            rack=rack,
            shelf=shelf,
            code=code,
            description=description,
            capacity=capacity
        )
        db.session.add(loc)
        db.session.commit()

        action = StaffAction(
            user_id=current_user.id,
            action_type='CREATE_LOCATION',
            target_type='StorageLocation',
            target_id=loc.id,
            details=f"Created storage location {loc.display_name} ({loc.code})"
        )
        db.session.add(action)
        db.session.commit()

        flash(f'Storage location "{loc.display_name}" created successfully.', 'success')
        return redirect(url_for('locations.list_locations'))

    return render_template('locations/form.html', is_edit=False, location=None)


@locations_bp.route('/<int:id>')
@login_required
def view_location(id):
    location = StorageLocation.query.get_or_404(id)
    batches = Batch.query.filter_by(location_id=location.id, status='active').all()
    qr_base64 = generate_qr_base64(get_location_qr_payload(location))

    return render_template(
        'locations/view.html',
        location=location,
        batches=batches,
        qr_base64=qr_base64
    )


@locations_bp.route('/transfer', methods=['GET', 'POST'])
@login_required
def transfer_stock():
    batches = Batch.query.filter(Batch.status == 'active', Batch.quantity > 0).all()
    locations = StorageLocation.query.filter_by(is_active=True).all()

    prefill_batch_id = request.args.get('batch_id', type=int)

    if request.method == 'POST':
        batch_id = int(request.form.get('batch_id'))
        to_location_id = int(request.form.get('to_location_id'))
        transfer_qty = int(request.form.get('quantity', 0))
        reason = request.form.get('reason', '').strip()

        batch = Batch.query.get_or_404(batch_id)
        to_location = StorageLocation.query.get_or_404(to_location_id)
        from_location_id = batch.location_id

        if from_location_id == to_location_id:
            flash('Source and destination locations cannot be the same.', 'warning')
            return redirect(url_for('locations.transfer_stock', batch_id=batch_id))

        if transfer_qty <= 0 or transfer_qty > batch.quantity:
            flash(f'Invalid transfer quantity. Available stock: {batch.quantity}', 'danger')
            return redirect(url_for('locations.transfer_stock', batch_id=batch_id))

        # Check destination capacity
        current_dest_batches = to_location.batch_count
        if current_dest_batches >= to_location.capacity:
            flash(f'Warning: Destination location {to_location.code} is at or above capacity ({to_location.capacity}).', 'warning')

        if transfer_qty == batch.quantity:
            # Full transfer: update current batch location
            batch.location_id = to_location_id
        else:
            # Partial transfer: deduct from current batch and create new batch entry in target location
            batch.quantity -= transfer_qty
            new_batch = Batch(
                medicine_id=batch.medicine_id,
                batch_number=batch.batch_number,
                quantity=transfer_qty,
                initial_quantity=transfer_qty,
                purchase_price=batch.purchase_price,
                selling_price=batch.selling_price,
                manufacturing_date=batch.manufacturing_date,
                expiry_date=batch.expiry_date,
                location_id=to_location_id,
                status='active',
                notes=f"Transferred from {batch.location.short_code if batch.location else 'Prev Loc'}"
            )
            db.session.add(new_batch)

        # Record movement
        ref_no = f"TRF-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        movement = StockMovement(
            batch_id=batch.id,
            movement_type='transferred',
            quantity=transfer_qty,
            from_location_id=from_location_id,
            to_location_id=to_location_id,
            reference_no=ref_no,
            reason=reason or f"Stock relocated from {from_location_id} to {to_location_id}",
            user_id=current_user.id
        )
        db.session.add(movement)

        action = StaffAction(
            user_id=current_user.id,
            action_type='STOCK_TRANSFER',
            target_type='Batch',
            target_id=batch.id,
            details=f"Transferred {transfer_qty} units of Batch #{batch.batch_number} to {to_location.display_name}"
        )
        db.session.add(action)
        db.session.commit()

        flash(
            f'Stock transferred successfully: {transfer_qty} units of Batch #{batch.batch_number} moved to {to_location.display_name}.',
            'success'
        )
        return redirect(url_for('locations.view_location', id=to_location_id))

    return render_template(
        'locations/transfer.html',
        batches=batches,
        locations=locations,
        prefill_batch_id=prefill_batch_id
    )


@locations_bp.route('/<int:id>/qr')
@login_required
def qr_sheet(id):
    location = StorageLocation.query.get_or_404(id)
    batches = Batch.query.filter_by(location_id=location.id, status='active').all()
    qr_base64 = generate_qr_base64(get_location_qr_payload(location))

    return render_template(
        'locations/qr_view.html',
        location=location,
        batches=batches,
        qr_base64=qr_base64
    )
