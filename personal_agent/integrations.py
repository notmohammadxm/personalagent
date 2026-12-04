from __future__ import annotations

import asyncio
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup
from .secrets import get_secret


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


class Integrations:
    def __init__(self, db, ai):
        self.db, self.ai = db, ai

    def _report(self, service: str, title: str, content: str):
        self.db.add_report(service, title, content)

    def sync_youtube(self) -> str:
        sources = self.db.list_sources("youtube")
        if not sources:
            return "No YouTube channels configured."
        notes = []
        ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
        for source in sources:
            raw = source["value"].strip()
            channel_id = raw if raw.startswith("UC") else ""
            if not channel_id:
                match = re.search(r"/channel/(UC[\w-]+)", raw)
                channel_id = match.group(1) if match else ""
            if not channel_id and raw.startswith("@"):
                raw = "https://www.youtube.com/" + raw
            if not channel_id and "youtube.com" in raw:
                try:
                    page = requests.get(raw, headers={"User-Agent": UA}, timeout=18)
                    page.raise_for_status()
                    m = re.search(r'"channelId":"(UC[\w-]+)"', page.text)
                    channel_id = m.group(1) if m else ""
                except Exception as exc:
                    notes.append(f"{source['value']}: {exc}")
                    continue
            if not channel_id:
                notes.append(f"{source['value']}: channel ID could not be resolved.")
                continue
            try:
                response = requests.get(
                    f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}",
                    headers={"User-Agent": UA}, timeout=20,
                )
                response.raise_for_status()
                root = __import__("xml.etree.ElementTree", fromlist=["ElementTree"]).fromstring(response.content)
                entries = []
                for item in root.findall("atom:entry", ns):
                    video_id = item.findtext("yt:videoId", default="", namespaces=ns)
                    title = item.findtext("atom:title", default="Untitled video", namespaces=ns)
                    link = item.find("atom:link", ns)
                    url = link.attrib.get("href", "") if link is not None else f"https://www.youtube.com/watch?v={video_id}"
                    entries.append({"id": video_id, "title": title, "url": url})
                if not entries:
                    notes.append(f"{source['value']}: no feed entries.")
                    continue
                old = source["last_marker"]
                if not old:
                    self.db.update_source_marker(source["id"], entries[0]["id"])
                    notes.append(f"{source['value']}: baseline saved ({len(entries)} recent videos).")
                    continue
                fresh = []
                for entry in entries:
                    if entry["id"] == old:
                        break
                    fresh.append(entry)
                if fresh:
                    for video in fresh:
                        self.db.add_task("Watch: " + video["title"], video["url"], "medium", "", "youtube")
                    self.db.update_source_marker(source["id"], entries[0]["id"])
                    summary = "\n".join(f"• {v['title']}\n{v['url']}" for v in reversed(fresh))
                    self._report("YouTube", f"{len(fresh)} new video(s)", summary)
                    notes.append(f"{source['value']}: {len(fresh)} new video(s) added to Todo.")
                else:
                    notes.append(f"{source['value']}: no new videos.")
            except Exception as exc:
                notes.append(f"{source['value']}: {exc}")
        return "\n".join(notes)

    def _telegram_posts(self, channel: str) -> list[dict[str, str]]:
        username = channel.strip().rstrip("/").split("/")[-1]
        if username.startswith("s/"):
            username = username[2:]
        if username.startswith("@"):
            username = username[1:]
        if not re.fullmatch(r"[A-Za-z0-9_]{4,}", username):
            raise ValueError("Enter a public Telegram channel username or t.me/s URL.")
        url = f"https://t.me/s/{username}"
        response = requests.get(url, headers={"User-Agent": UA}, timeout=25)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        result = []
        for wrap in soup.select(".tgme_widget_message_wrap[data-post]"):
            post_ref = wrap.get("data-post", "")
            post_id = post_ref.rsplit("/", 1)[-1]
            body = wrap.select_one(".tgme_widget_message_text")
            text = body.get_text(" ", strip=True) if body else ""
            link = "https://t.me/" + post_ref if post_ref else url
            if post_id:
                result.append({"id": post_id, "text": text or "[Media or non-text post]", "url": link})
        return result

    def sync_telegram(self) -> str:
        sources = self.db.list_sources("telegram")
        if not sources:
            return "No Telegram channels configured."
        notes = []
        for source in sources:
            try:
                posts = self._telegram_posts(source["value"])
                if not posts:
                    notes.append(f"{source['value']}: no public posts could be read.")
                    continue
                old = source["last_marker"]
                if not old:
                    self.db.update_source_marker(source["id"], posts[-1]["id"])
                    notes.append(f"{source['value']}: first snapshot saved ({len(posts)} visible posts).")
                    continue
                fresh = []
                for post in reversed(posts):
                    if post["id"] == old:
                        break
                    fresh.append(post)
                if fresh:
                    self.db.update_source_marker(source["id"], posts[-1]["id"])
                    source_text = "\n\n".join(f"{p['text']}\n{p['url']}" for p in fresh)
                    prompt = (
                        "Summarize these new Telegram channel posts in Persian. Compare only the supplied "
                        "new posts; group related points, identify announcements and actionable information. "
                        "Do not invent. Keep links.\n\n" + source_text[:14000]
                    )
                    summary, _ = self.ai.complete([
                        {"role": "system", "content": "You are a precise Persian channel-monitoring analyst."},
                        {"role": "user", "content": prompt},
                    ])
                    summary = summary or source_text[:12000]
                    self._report("Telegram", f"{source['value']} — {len(fresh)} new post(s)", summary)
                    notes.append(f"{source['value']}: {len(fresh)} new post(s), report saved.")
                else:
                    notes.append(f"{source['value']}: no new posts.")
            except Exception as exc:
                notes.append(f"{source['value']}: {exc}")
        return "\n".join(notes)

    def bale_login(self):
        session = self.db.get_setting("bale_session", "personalagent")
        app_dir = Path(sys.executable).resolve().parent
        helper = app_dir / "BaleLogin.exe"
        if helper.exists():
            return subprocess.Popen([str(helper), session], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        script = Path(__file__).resolve().parent.parent / "bale_login.py"
        if script.exists():
            return subprocess.Popen([sys.executable, str(script), session], creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0))
        raise RuntimeError("Bale login helper was not found. Run the developer login command from the project folder.")

    def sync_bale(self) -> str:
        chats = [x.strip() for x in self.db.get_setting("bale_chat_ids", "").splitlines() if x.strip()]
        if not chats:
            return "No Bale private chat or group IDs configured."
        try:
            from balelink import BaleClient
        except Exception as exc:
            return f"balelink is not available: {exc}"

        async def read_histories():
            output = []
            session = self.db.get_setting("bale_session", "personalagent")
            selected = {x.strip() for x in self.db.get_setting("bale_chat_ids", "").splitlines() if x.strip()}
            async with BaleClient(session) as client:
                dialogs = await client.dialogs()
                for chat in list(dialogs or [])[:80]:
                    chat_id = _text(getattr(chat, "id", getattr(chat, "chat_id", "")))
                    if not chat_id or (selected and chat_id not in selected):
                        continue
                    title = _text(getattr(chat, "title", "")) or _text(getattr(chat, "name", "")) or chat_id
                    try:
                        messages = list(await client.history(chat, 30) or [])
                        if not messages:
                            continue
                        newest_marker = _text(getattr(messages[0], "id", ""))
                        marker_key = "bale_marker_" + chat_id
                        previous = self.db.get_setting(marker_key, "")
                        fresh = []
                        for message in messages:  # balelink returns newest first
                            message_id = _text(getattr(message, "id", ""))
                            if previous and message_id == previous:
                                break
                            if not previous:
                                continue
                            if bool(getattr(message, "from_me", False)):
                                continue
                            body = _text(getattr(message, "text", ""))
                            if body:
                                sender = _text(getattr(message, "sender_id", ""))
                                created = _text(getattr(message, "date", ""))
                                fresh.append(f"[{title} | {sender} | {created}] {body}")
                        if newest_marker:
                            self.db.set_setting(marker_key, newest_marker)
                        if previous and fresh:
                            output.extend(reversed(fresh))
                    except Exception as exc:
                        output.append(f"[{title}] read error: {exc}")
            return output

        try:
            # This adapter only calls iter_history. It never calls send, edit, delete, forward or reaction methods.
            messages = asyncio.run(read_histories())
            if not messages:
                return "Bale scan completed; no new readable messages were found."
            content = "\n".join(messages)
            summary, _ = self.ai.complete([
                {"role": "system", "content": "پیام‌های جدید بله را به فارسی خلاصه کن. پیام‌هایی که از کاربر درخواست، سؤال یا پیگیری دارند جدا کن و برای هر مورد یک متن پیشنهادی برای پاسخ بنویس. هیچ پیامی ارسال نکن."},
                {"role": "user", "content": content[:16000]},
            ])
            report = summary or content[:12000]
            self._report("Bale", "New messages — private chats / groups", report)
            return "Bale report saved. Read-only history scan completed.\n" + report[:1000]
        except Exception as exc:
            return f"Bale sync failed: {exc}"

    def sync_github(self) -> str:
        username = self.db.get_setting("github_username", "").strip()
        token = get_secret("github_token")
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            if token:
                user = requests.get("https://api.github.com/user", headers=headers, timeout=20)
            elif username:
                user = requests.get(f"https://api.github.com/users/{username}", headers=headers, timeout=20)
            else:
                return "Enter your GitHub username or a read-only token in Settings."
            user.raise_for_status()
            profile = user.json()
            login = profile.get("login", username)
            if token and (not username or username.lower() == login.lower()):
                repos_url = "https://api.github.com/user/repos"
            else:
                repos_url = f"https://api.github.com/users/{login}/repos"
            repos = requests.get(
                repos_url,
                params={"per_page": 100, "sort": "updated", "visibility": "all"},
                headers=headers, timeout=25,
            )
            repos.raise_for_status()
            items = repos.json()
            lines = [
                f"GitHub account: {login}",
                f"Repositories returned: {len(items)}",
                f"Followers: {profile.get('followers', 0)} · Following: {profile.get('following', 0)}",
                f"Public profile: {profile.get('html_url', '')}",
                "",
            ]
            for repo in items[:40]:
                lines.append(
                    f"• {repo.get('full_name')} — ⭐ {repo.get('stargazers_count', 0)} "
                    f"· forks {repo.get('forks_count', 0)} · open issues {repo.get('open_issues_count', 0)} "
                    f"· pushed {repo.get('pushed_at', '')}"
                )
            content = "\n".join(lines)
            self._report("GitHub", f"GitHub overview — {login}", content)
            return content
        except Exception as exc:
            return f"GitHub read failed: {exc}"

    def sync_all(self) -> str:
        sections = []
        for label, fn in (
            ("YouTube", self.sync_youtube),
            ("Telegram", self.sync_telegram),
            ("Bale", self.sync_bale),
            ("GitHub", self.sync_github),
        ):
            try:
                sections.append(f"{label}\n{fn()}")
            except Exception as exc:
                sections.append(f"{label}\nSync error: {exc}")
        report = "\n\n".join(sections)
        self._report("System", "Startup synchronization", report)
        return report


def search_files(root: str, query: str, limit: int = 300) -> list[str]:
    path = Path(root).expanduser().resolve()
    if not path.exists() or not path.is_dir():
        raise ValueError("Choose an existing folder.")
    needle = query.casefold()
    ignored = {".git", "node_modules", "__pycache__", ".venv", "venv", "AppData"}
    found = []
    for item in path.rglob("*"):
        try:
            if any(part in ignored for part in item.parts):
                continue
            if item.is_file() and needle in item.name.casefold():
                found.append(str(item))
                if len(found) >= limit:
                    break
        except (PermissionError, OSError):
            continue
    return found


def organize_preview(folder: str) -> dict[str, list[str]]:
    root = Path(folder).expanduser().resolve()
    if not root.is_dir():
        raise ValueError("Choose an existing folder.")
    groups: dict[str, list[str]] = {}
    for item in root.iterdir():
        if not item.is_file():
            continue
        extension = item.suffix.lower().lstrip(".") or "no_extension"
        if extension in {"jpg", "jpeg", "png", "gif", "webp", "svg"}:
            category = "Images"
        elif extension in {"pdf", "doc", "docx", "txt", "md", "ppt", "pptx", "xlsx", "csv"}:
            category = "Documents"
        elif extension in {"mp4", "mkv", "mov", "mp3", "wav", "flac"}:
            category = "Media"
        elif extension in {"zip", "rar", "7z", "tar", "gz"}:
            category = "Archives"
        elif extension in {"exe", "msi", "bat", "ps1"}:
            category = "Installers"
        else:
            category = "Other"
        groups.setdefault(category, []).append(str(item))
    return groups


def organize_folder(folder: str, preview: dict[str, list[str]]) -> int:
    import shutil
    root = Path(folder).expanduser().resolve()
    moved = 0
    for category, paths in preview.items():
        destination = root / category
        destination.mkdir(exist_ok=True)
        for raw in paths:
            src = Path(raw).resolve()
            if src.parent != root or not src.is_file():
                continue
            target = destination / src.name
            if target.exists():
                target = destination / f"{src.stem}_{datetime.now().strftime('%H%M%S%f')}{src.suffix}"
            shutil.move(str(src), str(target))
            moved += 1
    return moved
