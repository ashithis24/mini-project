import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'medichain-360-super-secret-key-2026-production')
    
    # Database Configuration:
    # Supports MySQL via pymysql. If DB_TYPE is 'mysql' and credentials provided, it connects to MySQL.
    # Defaults to SQLite if MySQL is not reachable or DB_TYPE is 'sqlite' for immediate, self-contained execution.
    DB_TYPE = os.environ.get('DB_TYPE', 'sqlite').lower()
    DB_USER = os.environ.get('DB_USER', 'root')
    DB_PASSWORD = os.environ.get('DB_PASSWORD', '')
    DB_HOST = os.environ.get('DB_HOST', 'localhost')
    DB_PORT = os.environ.get('DB_PORT', '3306')
    DB_NAME = os.environ.get('DB_NAME', 'medichain360')

    if DB_TYPE == 'mysql':
        SQLALCHEMY_DATABASE_URI = f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    else:
        # Default zero-configuration SQLite storage
        SQLALCHEMY_DATABASE_URI = os.environ.get(
            'DATABASE_URL',
            f"sqlite:///{os.path.join(BASE_DIR, 'medichain360.db')}"
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_recycle': 280,
        'pool_pre_ping': True,
    }

    # Shelf life threshold configurations (in days)
    # Red: <= 0 days (already expired)
    # Yellow: 1 to 120 days (expiring within 4 months)
    # Amber: 121 to 180 days (expiring in 4 - 6 months)
    # Green: > 180 days (> 6 months)
    EXPIRY_YELLOW_DAYS = 120
    EXPIRY_AMBER_DAYS = 180

    # Slow moving stock inactivity threshold (days)
    SLOW_MOVING_DAYS = 60
    VERY_SLOW_MOVING_DAYS = 90

    # Low stock alert threshold
    DEFAULT_REORDER_LEVEL = 20

    # QR Code export directory
    QR_FOLDER = os.path.join(BASE_DIR, 'app', 'static', 'qrcodes')

class TestingConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(BASE_DIR, 'test_medichain360.db')}"
    WTF_CSRF_ENABLED = False
