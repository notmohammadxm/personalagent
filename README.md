# Personal Agent

A local-first Windows desktop personal assistant with a Persian AI chat, persistent memory, a single prioritized Todo list, and integrations for YouTube, public Telegram channels, Bale chats, GitHub and local folders.

## What is included

- **Desktop app:** PySide6 UI, dark monochrome theme, English interface typography, animated page transitions.
- **Main Chat:** Persian conversation with shared Todo and memory context. Purchase goals are created through a short conversational intake.
- **School Chat:** Paste your school profile, class timetable and background once in Settings. Then tell the School Chat about homework, study sessions and exams in natural Persian; it extracts actionable items and adds them to the central Todo list.
- **Todo:** To Do / In Progress / Done, priority Low / Medium / High / Urgent, source attribution and due-date field. Duplicate open task titles are suppressed.
- **Memory:** Local persistent notes and recent conversation history in SQLite.
- **YouTube:** Reads channel RSS feeds. Newly published videos after the first baseline scan become Todo items.
- **Telegram:** Reads public channel previews through t.me/s, compares post IDs to the last successful scan and stores a Persian summary of new posts.
- **Bale:** Uses the balelink Python package to read configured private chats and groups. The integration only calls history-reading methods and does not send, edit, delete or forward messages.
- **GitHub:** Read-only profile and public repository overview. A token can be stored in Windows Credential Manager for authenticated read access.
- **Files:** Search file names in a selected folder. Folder organization is previewed and requires an explicit confirmation before files are moved.
- **Startup synchronization:** Runs an integration scan whenever the app opens and records a report. A Sync all button is also available on the Overview page.

## Important integration limitations

### Bale

The current balelink release is an unofficial, alpha user-account client. Its published feature list supports private chats and groups, but explicitly does **not** support channels. Using an unofficial client against a normal account may also lead to account restrictions. The supported Bale interface is the official Bot API, which has different access permissions. This app therefore does not claim to read Bale channels. Use the Bale adapter only after reviewing the balelink security warning and accept the account risk.

The Bale history adapter is read-only by design: it calls only history iteration and never invokes message-writing methods. Set the private chat/group IDs in Settings. Use **Open Bale login** once to authenticate the selected session on this PC.

### First scan behavior

YouTube and Telegram establish a baseline on their first scan. This avoids dumping old posts/videos into Todo. Only items published after that baseline are treated as new. Bale also records a message marker before it reports later messages.

### AI providers

The app supports OpenAI-compatible chat-completions endpoints and local Ollama. Hybrid mode tries the configured cloud endpoint first and then Ollama. If neither is configured or available, local Todo, memory and basic school-task extraction still work, but natural-language reasoning and summaries are limited.

For local AI, install Ollama separately and pull a model such as qwen2.5:7b. The model is not bundled in the installer.

## Installation

Download PersonalAgent-Setup.exe from the latest Windows build release:
https://github.com/notmohammadxm/personalagent/releases/tag/latest-build

The application stores its SQLite database, logs and other local state under:

%LOCALAPPDATA%\PersonalAgent

API keys and the GitHub token are stored through the operating system keyring (Windows Credential Manager when running on Windows). Bale's session file is managed by balelink and must never be copied into this repository or shared.

## First-run setup

1. Open **Settings & Integrations**.
2. Select Hybrid, Cloud or Local AI. Add an OpenAI-compatible API key and model, or install Ollama and configure its URL/model.
3. Add YouTube channel URLs, handles or channel IDs, one per line.
4. Add public Telegram channel usernames or t.me/s channel links, one per line.
5. For Bale, click **Open Bale login** and complete the login in the console window. By default the app checks all available private/group dialogs; optionally enter chat IDs to restrict that scan.
6. Enter your GitHub username. An optional read-only personal access token enables authenticated read access.
7. Paste your long school context/timetable into **School Context** and save.
8. Return to Overview. The initial synchronization begins automatically.

## Build from source

Requirements: Windows 10/11, Python 3.11, and Inno Setup 6.

PowerShell commands:
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install pyinstaller
python -m compileall -q app.py bale_login.py personal_agent
python -m pytest -q
pyinstaller PersonalAgent.spec --clean --noconfirm
& "$env:ProgramFiles(x86)\Inno Setup 6\ISCC.exe" "installer\PersonalAgent.iss"

The installer is written to dist\installer\PersonalAgent-Setup.exe.

## GitHub Actions build

Every push to main and every manual workflow dispatch starts a Windows build. The workflow compiles the Python modules, runs tests, creates a PyInstaller bundle, produces the Inno Setup installer, uploads it as an Actions artifact and updates the prerelease tagged latest-build.

## Privacy and safety

- Data is stored locally by default.
- API credentials are stored through the OS keyring, not in source files or the SQLite database.
- Telegram and YouTube sources are public feeds/pages.
- Bale is an unofficial user-account integration. The app never sends or changes Bale messages.
- GitHub integration only performs GET requests.
- File organization only moves files after a preview and confirmation. No file deletion is implemented.
- Do not give the app access to folders or accounts you do not want it to inspect.

## Project status

The app and packaging workflow are maintained in this repository. A successful installer is available only after the Windows GitHub Actions workflow completes successfully.
