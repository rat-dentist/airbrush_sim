# main.py
# This is the main entry point for the application.
# It now correctly initializes and runs the PySide6 application.

import sys
from PySide6.QtWidgets import QApplication
from ui import AirbrushSimulator

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = AirbrushSimulator()
    window.show()
    sys.exit(app.exec())

