"""
Application entry point.

Usage:
    flask run                # development server, reads FLASK_APP=run.py
    python run.py            # equivalent, direct execution
    gunicorn "run:app"       # production WSGI server
"""

import os

from app import create_app
from app import db

app = create_app(os.environ.get("FLASK_CONFIG", "development"))

# Automatically create all database tables if they don't exist
with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=app.config["DEBUG"]
    )