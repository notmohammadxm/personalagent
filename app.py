from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from personal_agent.ai import AIEngine
from personal_agent.agent import PersonalAgent
from personal_agent.db import Database
from personal_agent.integrations import Integrations
from personal_agent.ui import MainWindow, STYLE


def data_directory() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    path = Path(base) / "PersonalAgent" if base else Path.home() / ".personalagent"
    path.mkdir(parents=True, exist_ok=True)
    return path


def main():
    data_dir = data_directory()
    logging.basicConfig(filename=data_dir / "personal-agent.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    app = QApplication(sys.argv)
    app.setApplicationName("Personal Agent")
    app.setOrganizationName("PersonalAgent")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLE)
    try:
        db = Database(data_dir / "personal-agent.sqlite3")
        ai = AIEngine(db)
        agent = PersonalAgent(db, ai)
        integrations = Integrations(db, ai)
        window = MainWindow(db, agent, integrations)
        window.show()
        return app.exec()
    except Exception as exc:
        logging.exception("Application startup failed")
        QMessageBox.critical(None, "Personal Agent", f"Application could not start:\n{exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
