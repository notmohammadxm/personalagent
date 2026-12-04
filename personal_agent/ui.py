from __future__ import annotations

import html
import json
from pathlib import Path

from PySide6.QtCore import Qt, QPropertyAnimation, QEasingCurve, QTimer, QThreadPool
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QFileDialog, QFormLayout, QFrame,
    QGraphicsOpacityEffect, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QPlainTextEdit,
    QScrollArea, QSizePolicy, QStackedWidget, QTextEdit, QTableWidget, QTableWidgetItem,
    QVBoxLayout, QWidget, QInputDialog
)

from .integrations import search_files, organize_preview, organize_folder
from .secrets import get_secret, save_secret


STYLE = """
* { font-family: "Segoe UI"; font-size: 10pt; }
QMainWindow, QWidget { background: #080808; color: #eeeeee; }
QFrame#Sidebar { background: #101010; border-right: 1px solid #252525; }
QLabel#Brand { font-size: 17pt; font-weight: 700; letter-spacing: 2px; color: #ffffff; }
QLabel#Eyebrow { color: #858585; font-size: 8pt; font-weight: 700; letter-spacing: 1.4px; }
QLabel#PageTitle { font-size: 23pt; font-weight: 650; color: #f7f7f7; }
QLabel#Muted { color: #8d8d8d; }
QPushButton { background: #191919; color: #ededed; border: 1px solid #303030; border-radius: 9px; padding: 10px 14px; }
QPushButton:hover { background: #252525; border-color: #606060; }
QPushButton:pressed { background: #333333; }
QPushButton#Nav { text-align: left; padding: 12px 14px; border: 1px solid transparent; background: transparent; color: #a4a4a4; }
QPushButton#Nav:hover { background: #1b1b1b; color: #fff; }
QPushButton#Nav[active="true"] { background: #242424; color: #fff; border: 1px solid #383838; }
QPushButton#Primary { background: #f2f2f2; color: #111111; font-weight: 700; border: none; }
QPushButton#Primary:hover { background: #d7d7d7; }
QLineEdit, QPlainTextEdit, QComboBox, QTableWidget { background: #111111; color: #f2f2f2; border: 1px solid #303030; border-radius: 8px; padding: 9px; selection-background-color: #555555; }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border-color: #858585; }
QComboBox QAbstractItemView { background: #171717; color: #fff; selection-background-color: #383838; }
QTableWidget { gridline-color: #2a2a2a; padding: 4px; }
QHeaderView::section { background: #191919; color: #a8a8a8; border: none; padding: 9px; }
QScrollBar:vertical { background: #0c0c0c; width: 9px; margin: 0; }
QScrollBar::handle:vertical { background: #373737; min-height: 22px; border-radius: 4px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QFrame#Card { background: #121212; border: 1px solid #292929; border-radius: 13px; }
QFrame#BubbleUser { background: #292929; border: 1px solid #3b3b3b; border-radius: 13px; }
QFrame#BubbleAgent { background: #111111; border: 1px solid #292929; border-radius: 13px; }
QFrame#Divider { background: #292929; max-height: 1px; }
QLabel#Metric { font-size: 26pt; font-weight: 700; color: #fff; }
QLabel#Body { color: #dedede; }
"""


def card(title: str, subtitle: str = "") -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(17, 15, 17, 17)
    layout.setSpacing(8)
    label = QLabel(title)
    label.setObjectName("Eyebrow")
    layout.addWidget(label)
    if subtitle:
        desc = QLabel(subtitle)
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        layout.addWidget(desc)
    return frame, layout


def page_header(title: str, subtitle: str = "") -> QVBoxLayout:
    layout = QVBoxLayout()
    label = QLabel(title)
    label.setObjectName("PageTitle")
    layout.addWidget(label)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setObjectName("Muted")
        layout.addWidget(sub)
    layout.addSpacing(12)
    return layout


class ChatPage(QWidget):
    def __init__(self, db, agent, mode: str):
        super().__init__()
        self.db, self.agent, self.mode = db, agent, mode
        self.pool = QThreadPool.globalInstance()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(14)
        root.addLayout(page_header("School Chat" if mode == "school" else "Main Chat",
            "Describe school work naturally. Messages with actionable homework and exams are added to Todo." if mode == "school"
            else "One assistant, shared memory, and tools across your personal workspace."))
        self.history = QTextEdit()
        self.history.setReadOnly(True)
        self.history.setPlaceholderText("Your conversation will appear here...")
        self.history.setStyleSheet("QPlainTextEdit{border:1px solid #282828;background:#0d0d0d;padding:15px;}")
        root.addWidget(self.history, 1)
        bottom = QHBoxLayout()
        self.entry = QPlainTextEdit()
        self.entry.setMaximumHeight(94)
        self.entry.setPlaceholderText("Write in Persian…  (Ctrl+Enter to send)")
        self.entry.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        self.send = QPushButton("Send  ↗")
        self.send.setObjectName("Primary")
        self.send.setMinimumWidth(105)
        self.send.clicked.connect(self.submit)
        bottom.addWidget(self.entry, 1)
        bottom.addWidget(self.send)
        root.addLayout(bottom)
        self.entry.installEventFilter(self)
        self._load_history()

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent
        if obj is self.entry and event.type() == QEvent.Type.KeyPress:
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.submit()
                return True
        return super().eventFilter(obj, event)

    def _append(self, role: str, text: str):
        prefix = "YOU" if role == "user" else "PERSONAL AGENT"
        direction = "rtl" if any("\u0600" <= c <= "\u06ff" for c in text) else "ltr"
        safe = html.escape(text).replace("\n", "<br>")
        self.history.append(
            f'<div style="margin:12px 0;color:#888;font-size:9pt;letter-spacing:1px">{prefix}</div>'
            f'<div dir="{direction}" style="background:{"#252525" if role=="user" else "#101010"};'
            f'border:1px solid #303030;border-radius:12px;padding:12px 14px;color:#eee;'
            f'margin-bottom:12px;line-height:1.55">{safe}</div>'
        )

    def _load_history(self):
        for msg in self.db.get_messages(self.mode, 80):
            self._append(msg["role"], msg["content"])

    def submit(self):
        text = self.entry.toPlainText().strip()
        if not text:
            return
        self.entry.clear()
        self._append("user", text)
        self.send.setEnabled(False)
        self.send.setText("Thinking…")
        worker = __import__("personal_agent.workers", fromlist=["Worker"]).Worker(self.agent.chat, text, self.mode)
        worker.signals.finished.connect(self._done)
        worker.signals.error.connect(self._error)
        self.pool.start(worker)

    def _done(self, answer):
        self._append("assistant", str(answer))
        self.send.setEnabled(True)
        self.send.setText("Send  ↗")

    def _error(self, error):
        self._append("assistant", "An error occurred:\n" + error[-1200:])
        self.send.setEnabled(True)
        self.send.setText("Send  ↗")


class TodoPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.addLayout(page_header("Todo", "One prioritized list for school, messages, videos and your own tasks."))
        actions = QHBoxLayout()
        add = QPushButton("+ Add task")
        add.setObjectName("Primary")
        add.clicked.connect(self.add_task)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        actions.addWidget(add)
        actions.addStretch()
        actions.addWidget(refresh)
        root.addLayout(actions)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Task", "Status", "Priority", "Source", "Due"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for i in range(1, 5):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        root.addWidget(self.table, 1)
        self.refresh()

    def _change(self, task_id: str, field: str, value: str):
        self.db.update_task(task_id, **{field: value})
        QTimer.singleShot(80, self.refresh)

    def add_task(self):
        title, ok = QInputDialog.getText(self, "New task", "Task description:")
        if ok and title.strip():
            self.db.add_task(title, source="manual")
            self.refresh()

    def refresh(self):
        tasks = self.db.list_tasks()
        self.table.setRowCount(len(tasks))
        for row, task in enumerate(tasks):
            title = QTableWidgetItem(task["title"])
            title.setData(Qt.ItemDataRole.UserRole, task["id"])
            self.table.setItem(row, 0, title)
            status = QComboBox()
            status.addItem("To Do", "todo")
            status.addItem("In Progress", "in_progress")
            status.addItem("Done", "done")
            status.setCurrentIndex(max(0, status.findData(task["status"])))
            status.currentIndexChanged.connect(lambda _, c=status, t=task["id"]: self._change(t, "status", c.currentData()))
            self.table.setCellWidget(row, 1, status)
            priority = QComboBox()
            for value, label in [("low", "Low"), ("medium", "Medium"), ("high", "High"), ("urgent", "Urgent")]:
                priority.addItem(label, value)
            priority.setCurrentIndex(max(0, priority.findData(task["priority"])))
            priority.currentIndexChanged.connect(lambda _, c=priority, t=task["id"]: self._change(t, "priority", c.currentData()))
            self.table.setCellWidget(row, 2, priority)
            self.table.setItem(row, 3, QTableWidgetItem(task["source"].title()))
            self.table.setItem(row, 4, QTableWidgetItem(task["due_at"] or "—"))
        self.table.resizeRowsToContents()


class DashboardPage(QWidget):
    def __init__(self, db, on_sync):
        super().__init__()
        self.db, self.on_sync = db, on_sync
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        header = QHBoxLayout()
        titles = page_header("Overview", "Your day, your tasks, and what's new across connected services.")
        header.addLayout(titles, 1)
        sync = QPushButton("↻  Sync all")
        sync.setObjectName("Primary")
        sync.clicked.connect(self.on_sync)
        header.addWidget(sync, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(header)
        grid = QGridLayout()
        self.metrics = []
        for i, label in enumerate(("OPEN TASKS", "URGENT", "IN PROGRESS", "COMPLETED")):
            frame, lay = card(label)
            value = QLabel("0")
            value.setObjectName("Metric")
            lay.addWidget(value)
            self.metrics.append(value)
            grid.addWidget(frame, 0, i)
        root.addLayout(grid)
        reports_frame, reports_layout = card("LATEST ACTIVITY", "Recent integration and system reports")
        self.reports = QPlainTextEdit()
        self.reports.setReadOnly(True)
        self.reports.setMinimumHeight(260)
        reports_layout.addWidget(self.reports)
        root.addWidget(reports_frame, 1)
        self.refresh()

    def refresh(self):
        tasks = self.db.list_tasks()
        self.metrics[0].setText(str(sum(t["status"] != "done" for t in tasks)))
        self.metrics[1].setText(str(sum(t["priority"] == "urgent" and t["status"] != "done" for t in tasks)))
        self.metrics[2].setText(str(sum(t["status"] == "in_progress" for t in tasks)))
        self.metrics[3].setText(str(sum(t["status"] == "done" for t in tasks)))
        lines = []
        for report in self.db.list_reports(18):
            lines.append(f"[{report['created_at'][:16].replace('T', ' ')}] {report['service']} — {report['title']}\n{report['content'][:600]}\n")
        self.reports.setPlainText("\n".join(lines) or "No reports yet. Startup sync runs automatically when the app opens.")


class GoalsPage(QWidget):
    def __init__(self, db):
        super().__init__()
        self.db = db
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.addLayout(page_header("Goals", "Purchase goals are created conversationally from Main Chat."))
        self.items = QVBoxLayout()
        root.addLayout(self.items, 1)
        self.refresh()

    def refresh(self):
        while self.items.count():
            item = self.items.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        goals = self.db.list_goals()
        if not goals:
            label = QLabel("No goals yet. Start in Main Chat, for example: «می‌خوام یک لپ‌تاپ بخرم».")
            label.setObjectName("Muted")
            self.items.addWidget(label)
        for goal in goals:
            frame, layout = card(goal["title"], goal.get("notes", ""))
            layout.addWidget(QLabel(f"Current budget: {goal['current_budget'] or '—'}    Target price: {goal['target_price'] or '—'}"))
            if goal["url"]:
                link = QLabel(f'<a style="color:#ddd" href="{html.escape(goal["url"])}">{html.escape(goal["url"])}</a>')
                link.setOpenExternalLinks(True)
                layout.addWidget(link)
            self.items.addWidget(frame)
        self.items.addStretch()


class FilesPage(QWidget):
    def __init__(self):
        super().__init__()
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.addLayout(page_header("File Explorer", "Search files or preview a folder organization plan before changing anything."))
        self.folder = QLineEdit(str(Path.home()))
        browse = QPushButton("Browse")
        browse.clicked.connect(self.pick_folder)
        row = QHBoxLayout()
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        root.addLayout(row)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search file names…")
        search = QPushButton("Search")
        search.clicked.connect(self.search)
        search_row = QHBoxLayout()
        search_row.addWidget(self.query, 1)
        search_row.addWidget(search)
        root.addLayout(search_row)
        self.results = QPlainTextEdit()
        self.results.setReadOnly(True)
        root.addWidget(self.results, 1)
        organize = QPushButton("Preview folder organization")
        organize.clicked.connect(self.preview)
        root.addWidget(organize)

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self, "Choose folder", self.folder.text())
        if path:
            self.folder.setText(path)

    def search(self):
        try:
            matches = search_files(self.folder.text(), self.query.text())
            self.results.setPlainText("\n".join(matches) if matches else "No matching files.")
        except Exception as exc:
            QMessageBox.warning(self, "Search failed", str(exc))

    def preview(self):
        try:
            plan = organize_preview(self.folder.text())
            count = sum(len(v) for v in plan.values())
            preview_text = "\n".join(f"{key}: {len(items)} file(s)" for key, items in plan.items())
            answer = QMessageBox.question(
                self, "Organization preview",
                f"{preview_text or 'No files to organize.'}\n\nMove {count} files into category folders?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if answer == QMessageBox.StandardButton.Yes:
                moved = organize_folder(self.folder.text(), plan)
                self.results.setPlainText(f"Moved {moved} files. No files were deleted.")
        except Exception as exc:
            QMessageBox.warning(self, "Organization failed", str(exc))


class MemoryPage(QWidget):
    def __init__(self, db, agent):
        super().__init__()
        self.db, self.agent = db, agent
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.addLayout(page_header("Memory", "Persistent local notes and context used by your agent."))
        actions = QHBoxLayout()
        add = QPushButton("+ Save memory")
        add.setObjectName("Primary")
        add.clicked.connect(self.add_memory)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        actions.addWidget(add)
        actions.addStretch()
        actions.addWidget(refresh)
        root.addLayout(actions)
        self.content = QPlainTextEdit()
        self.content.setReadOnly(True)
        root.addWidget(self.content, 1)
        self.refresh()

    def add_memory(self):
        text, ok = QInputDialog.getMultiLineText(self, "Save memory", "What should the agent remember?")
        if ok and text.strip():
            self.agent.remember(text)
            self.refresh()

    def refresh(self):
        rows = self.db.search_memories("", 100)
        self.content.setPlainText("\n\n".join(f"[{x['category']}] {x['created_at']}\n{x['content']}" for x in rows) or "No saved memories yet.")


class SettingsPage(QWidget):
    def __init__(self, db, on_save):
        super().__init__()
        self.db, self.on_save = db, on_save
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.addLayout(page_header("Settings & Integrations", "Credentials are saved in Windows Credential Manager via the system keyring."))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        form = QVBoxLayout(content)
        form.setSpacing(14)

        ai_frame, ai_layout = card("AI PROVIDERS", "Hybrid uses the cloud API when configured and falls back to local Ollama.")
        ai_form = QFormLayout()
        self.mode = QComboBox()
        self.mode.addItem("Hybrid (Cloud → Local)", "hybrid")
        self.mode.addItem("Cloud API only", "cloud")
        self.mode.addItem("Local Ollama only", "local")
        self.mode.setCurrentIndex(max(0, self.mode.findData(db.get_setting("ai_mode", "hybrid"))))
        self.cloud_base = QLineEdit(db.get_setting("cloud_base_url", "https://api.openai.com/v1"))
        self.cloud_model = QLineEdit(db.get_setting("cloud_model", "gpt-4o-mini"))
        self.cloud_key = QLineEdit(get_secret("cloud_api_key"))
        self.cloud_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ollama_url = QLineEdit(db.get_setting("ollama_url", "http://127.0.0.1:11434"))
        self.ollama_model = QLineEdit(db.get_setting("ollama_model", "qwen2.5:7b"))
        for label, widget in (("Provider mode", self.mode), ("API base URL", self.cloud_base),
                              ("API model", self.cloud_model), ("API key", self.cloud_key),
                              ("Ollama URL", self.ollama_url), ("Ollama model", self.ollama_model)):
            ai_form.addRow(label, widget)
        ai_layout.addLayout(ai_form)
        form.addWidget(ai_frame)

        source_frame, source_layout = card("MONITORED SOURCES", "One URL or ID per line. YouTube channels and public Telegram channels are checked on startup.")
        source_form = QFormLayout()
        self.youtube = QPlainTextEdit("\n".join(s["value"] for s in db.list_sources("youtube")))
        self.telegram = QPlainTextEdit("\n".join(s["value"] for s in db.list_sources("telegram")))
        self.youtube.setMaximumHeight(80)
        self.telegram.setMaximumHeight(80)
        self.bale_chats = QPlainTextEdit(db.get_setting("bale_chat_ids", ""))
        self.bale_chats.setMaximumHeight(80)
        self.bale_session = QLineEdit(db.get_setting("bale_session", "personalagent"))
        self.github_user = QLineEdit(db.get_setting("github_username", ""))
        self.github_token = QLineEdit(get_secret("github_token"))
        self.github_token.setEchoMode(QLineEdit.EchoMode.Password)
        source_form.addRow("YouTube channels", self.youtube)
        source_form.addRow("Telegram public channels", self.telegram)
        source_form.addRow("Bale private/group chat IDs (blank = all chats)", self.bale_chats)
        source_form.addRow("Bale session name", self.bale_session)
        source_form.addRow("GitHub username", self.github_user)
        source_form.addRow("GitHub read token (optional)", self.github_token)
        source_layout.addLayout(source_form)
        login = QPushButton("Open Bale login")
        login.clicked.connect(self.start_bale_login)
        source_layout.addWidget(login)
        form.addWidget(source_frame)

        school_frame, school_layout = card("SCHOOL CONTEXT", "Paste your long school profile, timetable and any background information here once.")
        self.school_context = QPlainTextEdit(db.get_setting("school_context", ""))
        self.school_context.setMinimumHeight(150)
        school_layout.addWidget(self.school_context)
        form.addWidget(school_frame)

        save = QPushButton("Save settings")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        form.addWidget(save)
        scroll.setWidget(content)
        root.addWidget(scroll, 1)

    def start_bale_login(self):
        try:
            from .integrations import Integrations
            Integrations(self.db, None).bale_login()
            QMessageBox.information(self, "Bale login", "A separate console was opened. Complete the login code flow there. The session file stays on this PC.")
        except Exception as exc:
            QMessageBox.warning(self, "Bale login", str(exc))

    def save(self):
        self.db.set_setting("ai_mode", self.mode.currentData())
        self.db.set_setting("cloud_base_url", self.cloud_base.text().strip())
        self.db.set_setting("cloud_model", self.cloud_model.text().strip())
        self.db.set_setting("ollama_url", self.ollama_url.text().strip())
        self.db.set_setting("ollama_model", self.ollama_model.text().strip())
        self.db.set_setting("bale_chat_ids", self.bale_chats.toPlainText().strip())
        self.db.set_setting("bale_session", self.bale_session.text().strip() or "personalagent")
        self.db.set_setting("github_username", self.github_user.text().strip())
        self.db.set_setting("school_context", self.school_context.toPlainText())
        save_secret("cloud_api_key", self.cloud_key.text().strip())
        save_secret("github_token", self.github_token.text().strip())
        for service, editor in (("youtube", self.youtube), ("telegram", self.telegram)):
            values = {line.strip() for line in editor.toPlainText().splitlines() if line.strip()}
            for source in self.db.list_sources(service):
                if source["value"] not in values:
                    self.db.delete_source(source["id"])
            for value in values:
                self.db.add_source(service, value)
        self.youtube.setPlainText("\n".join(x["value"] for x in self.db.list_sources("youtube")))
        self.telegram.setPlainText("\n".join(x["value"] for x in self.db.list_sources("telegram")))
        self.on_save()
        QMessageBox.information(self, "Settings saved", "Settings and source lists were saved.")


class MainWindow(QMainWindow):
    def __init__(self, db, agent, integrations):
        super().__init__()
        self.db, self.agent, self.integrations = db, agent, integrations
        self.pool = QThreadPool.globalInstance()
        self.setWindowTitle("Personal Agent")
        self.resize(1420, 900)
        self.setMinimumSize(1080, 700)
        central = QWidget()
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(235)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(17, 24, 17, 20)
        brand = QLabel("PERSONAL AI")
        brand.setObjectName("Brand")
        side.addWidget(brand)
        caption = QLabel("YOUR PRIVATE WORKSPACE")
        caption.setObjectName("Eyebrow")
        side.addWidget(caption)
        side.addSpacing(24)
        self.stack = QStackedWidget()
        self.pages = {}
        self.nav_buttons = {}
        nav_items = [
            ("Overview", "⌂"),
            ("Main Chat", "◉"),
            ("School Chat", "▤"),
            ("Todo", "☷"),
            ("Goals", "◎"),
            ("Files", "▧"),
            ("Memory", "◈"),
            ("Settings", "⚙"),
        ]
        for name, icon in nav_items:
            button = QPushButton(f"{icon}   {name}")
            button.setObjectName("Nav")
            button.setProperty("active", False)
            button.clicked.connect(lambda checked=False, n=name: self.navigate(n))
            side.addWidget(button)
            self.nav_buttons[name] = button
        side.addStretch()
        self.connection = QLabel("●  LOCAL DATABASE READY")
        self.connection.setObjectName("Eyebrow")
        side.addWidget(self.connection)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(central)

        self.pages["Overview"] = DashboardPage(db, self.sync_now)
        self.pages["Main Chat"] = ChatPage(db, agent, "main")
        self.pages["School Chat"] = ChatPage(db, agent, "school")
        self.pages["Todo"] = TodoPage(db)
        self.pages["Goals"] = GoalsPage(db)
        self.pages["Files"] = FilesPage()
        self.pages["Memory"] = MemoryPage(db, agent)
        self.pages["Settings"] = SettingsPage(db, self.refresh_all)
        for page in self.pages.values():
            self.stack.addWidget(page)
        self.navigate("Overview")
        QTimer.singleShot(1200, self.sync_now)

    def navigate(self, name: str):
        page = self.pages[name]
        self.stack.setCurrentWidget(page)
        for key, button in self.nav_buttons.items():
            button.setProperty("active", key == name)
            button.style().unpolish(button)
            button.style().polish(button)
        effect = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(effect)
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(240)
        animation.setStartValue(0.35)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.finished.connect(lambda: page.setGraphicsEffect(None))
        animation.start()
        self._current_animation = animation
        if name == "Todo":
            page.refresh()
        elif name == "Overview":
            page.refresh()
        elif name == "Goals":
            page.refresh()
        elif name == "Memory":
            page.refresh()

    def refresh_all(self):
        for name in ("Overview", "Todo", "Goals", "Memory"):
            self.pages[name].refresh()
        self.connection.setText("●  SETTINGS SAVED")

    def sync_now(self):
        self.connection.setText("●  SYNCING SOURCES…")
        worker = __import__("personal_agent.workers", fromlist=["Worker"]).Worker(self.integrations.sync_all)
        worker.signals.finished.connect(self._sync_done)
        worker.signals.error.connect(self._sync_error)
        self.pool.start(worker)

    def _sync_done(self, result):
        self.refresh_all()
        self.connection.setText("●  SYNC COMPLETE")
        if "Bale\n" in str(result) and "read-only" in str(result).lower():
            pass

    def _sync_error(self, error):
        self.connection.setText("●  SYNC ERROR")
        QMessageBox.warning(self, "Synchronization error", error[-1800:])
