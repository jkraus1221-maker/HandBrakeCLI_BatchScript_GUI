"""Application entry point.

Keeping startup code small makes errors easier to diagnose and allows the GUI,
database, media tools, and worker logic to be tested separately.
"""
from app.gui import run_application

if __name__ == "__main__":
    raise SystemExit(run_application())
