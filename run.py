import os
from app import create_app, db

app = create_app()

if __name__ == '__main__':
    with app.app_context():
        # Auto-create tables if they don't exist yet
        db.create_all()
    
    port = int(os.environ.get('PORT', 5000))
    host = os.environ.get('HOST', '127.0.0.1')
    debug = os.environ.get('FLASK_DEBUG', '1') == '1'

    print(f"Starting MediChain 360 Server on http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)
