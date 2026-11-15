from datetime import date
from flask import Blueprint, jsonify, request
from flask_login import login_required
from app.models import db, Medicine, Batch, StorageLocation, StockMovement
from app.services.expiry_service import get_expiry_summary
from app.services.fefo_service import get_fefo_recommendations, FEFOException

api_bp = Blueprint('api', __name__)

@api_bp.route('/dashboard/stats')
@login_required
def dashboard_stats():
    expiry_stats = get_expiry_summary()

    # Category counts
    categories = db.session.query(Medicine.category, db.func.count(Medicine.id)).group_by(Medicine.category).all()

    # Recent movements count by type
    mov_types = db.session.query(
        StockMovement.movement_type, db.func.count(StockMovement.id)
    ).group_by(StockMovement.movement_type).all()

    return jsonify({
        'expiry': expiry_stats,
        'categories': [{'category': c[0], 'count': c[1]} for c in categories],
        'movements_by_type': [{'type': m[0], 'count': m[1]} for m in mov_types]
    })


@api_bp.route('/fefo/recommend/<int:med_id>')
@login_required
def fefo_recommend(med_id):
    qty = request.args.get('qty', default=1, type=int)
    try:
        data = get_fefo_recommendations(med_id, requested_qty=qty)
        return jsonify({'success': True, 'data': data})
    except FEFOException as e:
        return jsonify({'success': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': 'Internal server error'}), 500


@api_bp.route('/locations/<int:loc_id>/batches')
@login_required
def location_batches(loc_id):
    batches = Batch.query.filter_by(location_id=loc_id, status='active').all()
    return jsonify({
        'location_id': loc_id,
        'batches': [b.to_dict() for b in batches]
    })
