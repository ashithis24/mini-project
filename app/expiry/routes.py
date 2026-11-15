from datetime import date, datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from app.models import db, Batch, Notification, StaffAction, StorageLocation
from app.services.expiry_service import run_daily_expiry_check, get_expiry_summary

expiry_bp = Blueprint('expiry', __name__)

@expiry_bp.route('/monitor')
@login_required
def monitor():
    status_filter = request.args.get('status', 'all').lower()
    search = request.args.get('search', '').strip()

    today = date.today()
    query = Batch.query.filter(Batch.status.in_(['active', 'quarantined']), Batch.quantity > 0)

    if search:
        query = query.join(Batch.medicine).filter(
            (Batch.batch_number.ilike(f'%{search}%')) |
            (Batch.medicine.property.mapper.class_.name.ilike(f'%{search}%'))
        )

    all_batches = query.order_by(Batch.expiry_date.asc()).all()

    # Filter batches by expiry status
    filtered_batches = []
    for b in all_batches:
        status = b.expiry_status
        if status_filter == 'all':
            filtered_batches.append(b)
        elif status_filter == status:
            filtered_batches.append(b)

    summary = get_expiry_summary()

    return render_template(
        'expiry/monitor.html',
        batches=filtered_batches,
        current_filter=status_filter,
        summary=summary,
        search=search
    )


@expiry_bp.route('/notifications')
@login_required
def notifications():
    filter_type = request.args.get('type', 'all')
    status = request.args.get('status', 'unread')  # unread, all, acknowledged

    query = Notification.query

    if status == 'unread':
        query = query.filter_by(is_acknowledged=False)
    elif status == 'acknowledged':
        query = query.filter_by(is_acknowledged=True)

    if filter_type != 'all':
        query = query.filter_by(notification_type=filter_type)

    notifs = query.order_by(Notification.created_at.desc()).all()

    unread_count = Notification.query.filter_by(is_acknowledged=False).count()
    ack_count = Notification.query.filter_by(is_acknowledged=True).count()

    return render_template(
        'expiry/notifications.html',
        notifications=notifs,
        unread_count=unread_count,
        ack_count=ack_count,
        current_status=status,
        current_type=filter_type
    )


@expiry_bp.route('/notifications/<int:id>/acknowledge', methods=['POST'])
@login_required
def acknowledge_notification(id):
    notif = Notification.query.get_or_404(id)
    action_taken = request.form.get('action_taken', '').strip()
    batch_action = request.form.get('batch_action', 'none')

    notif.is_acknowledged = True
    notif.acknowledged_by = current_user.id
    notif.acknowledged_at = datetime.utcnow()
    notif.action_taken = action_taken or "Acknowledged by Staff"

    # Optional batch action triggered from modal
    if notif.batch and batch_action == 'quarantine':
        notif.batch.status = 'quarantined'
    elif notif.batch and batch_action == 'dispose':
        notif.batch.status = 'disposed'
        notif.batch.quantity = 0

    log_action = StaffAction(
        user_id=current_user.id,
        action_type='ACKNOWLEDGE_ALERT',
        target_type='Notification',
        target_id=notif.id,
        details=f"Acknowledged alert '{notif.title}' with action: {notif.action_taken} (Batch Status: {batch_action})"
    )
    db.session.add(log_action)
    db.session.commit()

    flash('Notification has been acknowledged and action recorded.', 'success')
    return redirect(url_for('expiry.notifications'))


@expiry_bp.route('/check-now', methods=['POST'])
@login_required
def check_now():
    new_alerts = run_daily_expiry_check(user_id=current_user.id)
    flash(f'Automated Expiry Scan Complete. {new_alerts} new alert(s) generated.', 'info')
    return redirect(request.referrer or url_for('expiry.notifications'))
