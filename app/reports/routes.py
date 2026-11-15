import csv
import io
from datetime import date, datetime
from flask import Blueprint, render_template, request, make_response, Response
from flask_login import login_required
from app.models import db, Medicine, Batch, StockMovement, StorageLocation
from app.services.slow_moving_service import get_slow_moving_summary
from app.services.expiry_service import get_expiry_summary

reports_bp = Blueprint('reports', __name__)

@reports_bp.route('/slow-moving')
@login_required
def slow_moving():
    inactivity_days = request.args.get('days', default=60, type=int)
    summary = get_slow_moving_summary(inactivity_days=inactivity_days)

    return render_template(
        'reports/slow_moving.html',
        summary=summary,
        inactivity_days=inactivity_days
    )


@reports_bp.route('/wastage')
@login_required
def wastage_report():
    today = date.today()

    # 1. Disposed movements
    disposed_movements = StockMovement.query.filter_by(movement_type='disposed')\
        .order_by(StockMovement.timestamp.desc()).all()

    total_disposed_units = sum(m.quantity for m in disposed_movements)
    total_disposed_loss = sum(
        float(m.quantity * (m.batch.purchase_price if m.batch and m.batch.purchase_price else 0))
        for m in disposed_movements
    )

    # 2. Currently expired stock not yet disposed
    expired_batches = Batch.query.filter(
        Batch.quantity > 0,
        Batch.expiry_date < today,
        Batch.status != 'disposed'
    ).all()

    total_expired_units = sum(b.quantity for b in expired_batches)
    total_expired_loss = sum(float(b.quantity * (b.purchase_price or 0)) for b in expired_batches)

    # Combined financial loss
    grand_total_loss = total_disposed_loss + total_expired_loss

    return render_template(
        'reports/wastage.html',
        disposed_movements=disposed_movements,
        expired_batches=expired_batches,
        total_disposed_units=total_disposed_units,
        total_disposed_loss=round(total_disposed_loss, 2),
        total_expired_units=total_expired_units,
        total_expired_loss=round(total_expired_loss, 2),
        grand_total_loss=round(grand_total_loss, 2)
    )


@reports_bp.route('/inventory-summary')
@login_required
def inventory_summary():
    medicines = Medicine.query.order_by(Medicine.name.asc()).all()
    batches = Batch.query.filter(Batch.status == 'active', Batch.quantity > 0).all()

    total_cost_valuation = sum(float(b.quantity * (b.purchase_price or 0)) for b in batches)
    total_retail_valuation = sum(float(b.quantity * (b.selling_price or 0)) for b in batches)
    potential_margin = total_retail_valuation - total_cost_valuation

    return render_template(
        'reports/inventory_summary.html',
        medicines=medicines,
        total_cost_valuation=round(total_cost_valuation, 2),
        total_retail_valuation=round(total_retail_valuation, 2),
        potential_margin=round(potential_margin, 2),
        total_active_batches=len(batches),
        total_units=sum(b.quantity for b in batches)
    )


@reports_bp.route('/export-csv/<report_type>')
@login_required
def export_csv(report_type):
    si = io.StringIO()
    writer = csv.writer(si)

    if report_type == 'inventory':
        writer.writerow(['Medicine Name', 'Category', 'Manufacturer', 'Batch Number', 'Qty', 'Unit', 'Purchase Price', 'Selling Price', 'Mfg Date', 'Expiry Date', 'Status', 'Location'])
        batches = Batch.query.all()
        for b in batches:
            writer.writerow([
                b.medicine.name if b.medicine else '',
                b.medicine.category if b.medicine else '',
                b.medicine.manufacturer if b.medicine else '',
                b.batch_number,
                b.quantity,
                b.medicine.unit if b.medicine else '',
                float(b.purchase_price or 0),
                float(b.selling_price or 0),
                b.manufacturing_date,
                b.expiry_date,
                b.status,
                b.location_exact_display
            ])
        filename = f"medichain360_inventory_{date.today().strftime('%Y%m%d')}.csv"

    elif report_type == 'movements':
        writer.writerow(['Timestamp', 'Movement Type', 'Medicine', 'Batch', 'Quantity', 'From Location', 'To Location', 'Ref No', 'Reason', 'Staff User'])
        movements = StockMovement.query.order_by(StockMovement.timestamp.desc()).all()
        for m in movements:
            writer.writerow([
                m.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
                m.movement_type,
                m.batch.medicine.name if (m.batch and m.batch.medicine) else '',
                m.batch.batch_number if m.batch else '',
                m.quantity,
                m.from_location.display_name if m.from_location else 'External/Intake',
                m.to_location.display_name if m.to_location else 'Dispensed/Disposed',
                m.reference_no,
                m.reason,
                m.user.full_name if m.user else 'System'
            ])
        filename = f"medichain360_movements_{date.today().strftime('%Y%m%d')}.csv"

    else:
        writer.writerow(['Report type not found'])
        filename = "export.csv"

    output = make_response(si.getvalue())
    output.headers["Content-Disposition"] = f"attachment; filename={filename}"
    output.headers["Content-type"] = "text/csv"
    return output
