import os
from flask import Flask, render_template, redirect, url_for
from flask_login import LoginManager
from app.models import db, User
from config import Config

login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please log in to access this page.'
login_manager.login_message_category = 'warning'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize extensions
    db.init_app(app)
    login_manager.init_app(app)

    # Ensure required static directories exist
    os.makedirs(app.config.get('QR_FOLDER', os.path.join(app.root_path, 'static', 'qrcodes')), exist_ok=True)

    # Register blueprints
    from app.auth.routes import auth_bp
    from app.dashboard.routes import dashboard_bp
    from app.inventory.routes import inventory_bp
    from app.expiry.routes import expiry_bp
    from app.locations.routes import locations_bp
    from app.movements.routes import movements_bp
    from app.reports.routes import reports_bp
    from app.api.routes import api_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(inventory_bp, url_prefix='/inventory')
    app.register_blueprint(expiry_bp, url_prefix='/expiry')
    app.register_blueprint(locations_bp, url_prefix='/locations')
    app.register_blueprint(movements_bp, url_prefix='/movements')
    app.register_blueprint(reports_bp, url_prefix='/reports')
    app.register_blueprint(api_bp, url_prefix='/api')

    # Custom Jinja Template Filters
    @app.template_filter('format_date')
    def format_date_filter(val, format='%Y-%m-%d'):
        if not val:
            return ''
        if hasattr(val, 'strftime'):
            return val.strftime(format)
        return str(val)

    @app.template_filter('currency')
    def currency_filter(val):
        try:
            return f"${float(val):,.2f}"
        except (ValueError, TypeError):
            return "$0.00"

    # Context processor for global badge counts (e.g. unacknowledged notifications)
    @app.context_processor
    def inject_global_metrics():
        from app.models import Notification
        try:
            unread_alerts = Notification.query.filter_by(is_acknowledged=False).count()
        except Exception:
            unread_alerts = 0
        return dict(unread_alerts_count=unread_alerts)

    # Error Handlers
    @app.errorhandler(404)
    def page_not_found(e):
        return render_template('errors/404.html'), 404

    @app.errorhandler(500)
    def internal_server_error(e):
        return render_template('errors/500.html'), 500

    return app
