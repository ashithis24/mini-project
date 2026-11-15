from datetime import datetime, date
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, Medicine, Batch, StorageLocation, StockMovement, StaffAction
from app.services.qr_service import generate_qr_base64, get_batch_qr_payload

inventory_bp = Blueprint('inventory', __name__)

@inventory_bp.route('/')
@login_required
def list_medicines():
    search = request.args.get('search', '').strip()
    category = request.args.get('category', '').strip()
    filter_status = request.args.get('filter', '').strip()

    query = Medicine.query

    if search:
        query = query.filter(
            (Medicine.name.ilike(f'%{search}%')) |
            (Medicine.generic_name.ilike(f'%{search}%')) |
            (Medicine.manufacturer.ilike(f'%{search}%'))
        )

    if category:
        query = query.filter_by(category=category)

    medicines = query.order_by(Medicine.name.asc()).all()

    # Filter by low stock if selected
    if filter_status == 'low_stock':
        medicines = [m for m in medicines if m.is_low_stock]
    elif filter_status == 'out_of_stock':
        medicines = [m for m in medicines if m.total_stock == 0]

    all_categories = [c[0] for c in db.session.query(Medicine.category).distinct().all()]

    return render_template(
        'inventory/list.html',
        medicines=medicines,
        categories=all_categories,
        search=search,
        selected_category=category,
        filter_status=filter_status
    )


@inventory_bp.route('/add', methods=['GET', 'POST'])
@login_required
def add_medicine():
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        generic_name = request.form.get('generic_name', '').strip()
        category = request.form.get('category', '').strip()
        manufacturer = request.form.get('manufacturer', '').strip()
        dosage_form = request.form.get('dosage_form', 'Tablet').strip()
        strength = request.form.get('strength', '').strip()
        unit = request.form.get('unit', 'Strips').strip()
        reorder_level = int(request.form.get('reorder_level', 20))
        description = request.form.get('description', '').strip()

        if not name or not category or not manufacturer:
            flash('Medicine name, category, and manufacturer are required fields.', 'danger')
            return render_template('inventory/form.html', is_edit=False)

        medicine = Medicine(
            name=name,
            generic_name=generic_name,
            category=category,
            manufacturer=manufacturer,
            dosage_form=dosage_form,
            strength=strength,
            unit=unit,
            reorder_level=reorder_level,
            description=description
        )
        db.session.add(medicine)
        db.session.commit()

        action = StaffAction(
            user_id=current_user.id,
            action_type='CREATE_MEDICINE',
            target_type='Medicine',
            target_id=medicine.id,
            details=f"Added medicine {medicine.name} ({medicine.category})"
        )
        db.session.add(action)
        db.session.commit()

        flash(f'Medicine "{medicine.name}" created successfully. You can now add batches.', 'success')
        return redirect(url_for('inventory.view_medicine', id=medicine.id))

    return render_template('inventory/form.html', is_edit=False, medicine=None)


@inventory_bp.route('/<int:id>/edit', methods=['GET', 'POST'])
@login_required
def edit_medicine(id):
    medicine = Medicine.query.get_or_404(id)

    if request.method == 'POST':
        medicine.name = request.form.get('name', '').strip()
        medicine.generic_name = request.form.get('generic_name', '').strip()
        medicine.category = request.form.get('category', '').strip()
        medicine.manufacturer = request.form.get('manufacturer', '').strip()
        medicine.dosage_form = request.form.get('dosage_form', 'Tablet').strip()
        medicine.strength = request.form.get('strength', '').strip()
        medicine.unit = request.form.get('unit', 'Strips').strip()
        medicine.reorder_level = int(request.form.get('reorder_level', 20))
        medicine.description = request.form.get('description', '').strip()

        if not medicine.name or not medicine.category or not medicine.manufacturer:
            flash('Medicine name, category, and manufacturer cannot be empty.', 'danger')
            return render_template('inventory/form.html', is_edit=True, medicine=medicine)

        db.session.commit()

        action = StaffAction(
            user_id=current_user.id,
            action_type='EDIT_MEDICINE',
            target_type='Medicine',
            target_id=medicine.id,
            details=f"Updated details for medicine {medicine.name}"
        )
        db.session.add(action)
        db.session.commit()

        flash(f'Medicine "{medicine.name}" updated successfully.', 'success')
        return redirect(url_for('inventory.view_medicine', id=medicine.id))

    return render_template('inventory/form.html', is_edit=True, medicine=medicine)


@inventory_bp.route('/<int:id>')
@login_required
def view_medicine(id):
    medicine = Medicine.query.get_or_404(id)
    batches = Batch.query.filter_by(medicine_id=medicine.id).order_by(Batch.expiry_date.asc()).all()
    locations = StorageLocation.query.filter_by(is_active=True).all()

    # Generate QR codes for batches
    batch_qrs = {}
    for b in batches:
        batch_qrs[b.id] = generate_qr_base64(get_batch_qr_payload(b))

    return render_template(
        'inventory/view.html',
        medicine=medicine,
        batches=batches,
        locations=locations,
        batch_qrs=batch_qrs
    )


@inventory_bp.route('/<int:id>/add-batch', methods=['GET', 'POST'])
@login_required
def add_batch(id):
    medicine = Medicine.query.get_or_404(id)
    locations = StorageLocation.query.filter_by(is_active=True).all()

    if request.method == 'POST':
        batch_number = request.form.get('batch_number', '').strip()
        quantity = int(request.form.get('quantity', 0))
        purchase_price = float(request.form.get('purchase_price', 0.0))
        selling_price = float(request.form.get('selling_price', 0.0))
        mfg_date_str = request.form.get('manufacturing_date')
        exp_date_str = request.form.get('expiry_date')
        location_id = int(request.form.get('location_id'))
        notes = request.form.get('notes', '').strip()

        if not batch_number or not exp_date_str or not mfg_date_str or not location_id:
            flash('Batch number, dates, and storage location are required.', 'danger')
            return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=False)

        try:
            mfg_date = datetime.strptime(mfg_date_str, '%Y-%m-%d').date()
            exp_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()
        except ValueError:
            flash('Invalid date format. Please use YYYY-MM-DD.', 'danger')
            return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=False)

        if exp_date <= mfg_date:
            flash('Expiry date must be after manufacturing date.', 'danger')
            return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=False)

        # Check for duplicate batch number under same medicine
        existing = Batch.query.filter_by(medicine_id=medicine.id, batch_number=batch_number).first()
        if existing:
            flash(f'Batch #{batch_number} already exists for this medicine.', 'warning')
            return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=False)

        batch = Batch(
            medicine_id=medicine.id,
            batch_number=batch_number,
            quantity=quantity,
            initial_quantity=quantity,
            purchase_price=purchase_price,
            selling_price=selling_price,
            manufacturing_date=mfg_date,
            expiry_date=exp_date,
            location_id=location_id,
            status='active',
            notes=notes
        )
        db.session.add(batch)
        db.session.flush()

        # Record movement: Received
        movement = StockMovement(
            batch_id=batch.id,
            movement_type='received',
            quantity=quantity,
            from_location_id=None,
            to_location_id=location_id,
            reference_no=f"RECV-{datetime.utcnow().strftime('%Y%m%d%H%M')}",
            reason=f"Initial stock intake for Batch #{batch.batch_number}",
            user_id=current_user.id
        )
        db.session.add(movement)

        action = StaffAction(
            user_id=current_user.id,
            action_type='ADD_BATCH',
            target_type='Batch',
            target_id=batch.id,
            details=f"Added Batch #{batch.batch_number} (Qty: {quantity}) to {batch.location_exact_display}"
        )
        db.session.add(action)
        db.session.commit()

        flash(f'Batch #{batch.batch_number} added successfully and placed in {batch.location_exact_display}.', 'success')
        return redirect(url_for('inventory.view_medicine', id=medicine.id))

    return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=False, batch=None)


@inventory_bp.route('/batch/<int:batch_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    medicine = batch.medicine
    locations = StorageLocation.query.filter_by(is_active=True).all()

    if request.method == 'POST':
        batch.batch_number = request.form.get('batch_number', '').strip()
        batch.quantity = int(request.form.get('quantity', batch.quantity))
        batch.purchase_price = float(request.form.get('purchase_price', batch.purchase_price))
        batch.selling_price = float(request.form.get('selling_price', batch.selling_price))
        mfg_date_str = request.form.get('manufacturing_date')
        exp_date_str = request.form.get('expiry_date')
        new_location_id = int(request.form.get('location_id'))
        batch.notes = request.form.get('notes', '').strip()

        if mfg_date_str:
            batch.manufacturing_date = datetime.strptime(mfg_date_str, '%Y-%m-%d').date()
        if exp_date_str:
            batch.expiry_date = datetime.strptime(exp_date_str, '%Y-%m-%d').date()

        # If location changed via edit, record a transfer
        if new_location_id != batch.location_id:
            old_loc = batch.location_id
            batch.location_id = new_location_id
            movement = StockMovement(
                batch_id=batch.id,
                movement_type='transferred',
                quantity=batch.quantity,
                from_location_id=old_loc,
                to_location_id=new_location_id,
                reference_no=f"RELOC-{datetime.utcnow().strftime('%Y%m%d%H%M')}",
                reason="Storage location updated via batch editor",
                user_id=current_user.id
            )
            db.session.add(movement)

        db.session.commit()

        action = StaffAction(
            user_id=current_user.id,
            action_type='EDIT_BATCH',
            target_type='Batch',
            target_id=batch.id,
            details=f"Updated batch details for #{batch.batch_number}"
        )
        db.session.add(action)
        db.session.commit()

        flash(f'Batch #{batch.batch_number} updated successfully.', 'success')
        return redirect(url_for('inventory.view_medicine', id=medicine.id))

    return render_template('inventory/batch_form.html', medicine=medicine, locations=locations, is_edit=True, batch=batch)


@inventory_bp.route('/batch/<int:batch_id>/quarantine', methods=['POST'])
@login_required
def quarantine_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    batch.status = 'quarantined'
    
    action = StaffAction(
        user_id=current_user.id,
        action_type='QUARANTINE_BATCH',
        target_type='Batch',
        target_id=batch.id,
        details=f"Quarantined Batch #{batch.batch_number} at {batch.location_exact_display}."
    )
    db.session.add(action)
    db.session.commit()
    flash(f'Batch #{batch.batch_number} has been placed in quarantine. It cannot be issued.', 'warning')
    return redirect(request.referrer or url_for('inventory.view_medicine', id=batch.medicine_id))


@inventory_bp.route('/batch/<int:batch_id>/activate', methods=['POST'])
@login_required
def activate_batch(batch_id):
    batch = Batch.query.get_or_404(batch_id)
    if batch.is_expired:
        flash(f'Safety lock: Cannot activate Batch #{batch.batch_number} because it has already expired!', 'danger')
        return redirect(request.referrer or url_for('inventory.view_medicine', id=batch.medicine_id))

    batch.status = 'active'
    db.session.commit()
    flash(f'Batch #{batch.batch_number} has been restored to active status.', 'success')
    return redirect(request.referrer or url_for('inventory.view_medicine', id=batch.medicine_id))


@inventory_bp.route('/<int:id>/delete', methods=['POST'])
@login_required
def delete_medicine(id):
    medicine = Medicine.query.get_or_404(id)
    active_stock = sum(b.quantity for b in medicine.batches if b.quantity > 0)
    if active_stock > 0:
        flash(f'Cannot delete "{medicine.name}" because it still has {active_stock} active units in stock across batches.', 'danger')
        return redirect(url_for('inventory.view_medicine', id=medicine.id))

    med_name = medicine.name
    db.session.delete(medicine)
    db.session.commit()

    action = StaffAction(
        user_id=current_user.id,
        action_type='DELETE_MEDICINE',
        target_type='Medicine',
        target_id=id,
        details=f"Deleted medicine {med_name}."
    )
    db.session.add(action)
    db.session.commit()

    flash(f'Medicine "{med_name}" has been removed.', 'info')
    return redirect(url_for('inventory.list_medicines'))
