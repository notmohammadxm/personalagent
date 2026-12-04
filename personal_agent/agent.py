from __future__ import annotations

import json
import re
from urllib.parse import urlparse


def _contains(text: str, terms: tuple[str, ...]) -> bool:
    value = text.lower()
    return any(term in value for term in terms)


def _urls(text: str) -> list[str]:
    return re.findall(r"https?://[^\s]+", text)


def _priority(text: str) -> str:
    value = text.lower()
    if any(x in value for x in ("فوری", "امروز", "فردا امتحان", "urgent", "asap")):
        return "urgent"
    if any(x in value for x in ("امتحان", "deadline", "ددلاین", "تحویل", "پروژه")):
        return "high"
    return "medium"


class PersonalAgent:
    def __init__(self, db, ai):
        self.db, self.ai = db, ai

    def _context(self, query: str) -> str:
        tasks = self.db.list_tasks()[:12]
        memories = self.db.search_memories(query, 8)
        return (
            "Open tasks: " + json.dumps(tasks, ensure_ascii=False) +
            "\nRelevant memory: " + json.dumps(memories, ensure_ascii=False)
        )

    def _task_extraction(self, text: str) -> list[dict]:
        result = self.ai.json_result(
            'Extract actionable school homework, study and exam items from this Persian message. '
            'Return {"tasks":[{"title":"short Persian title","details":"context","priority":"low|medium|high|urgent","due_at":"ISO date or empty"}]}. '
            'Do not invent dates. Return an empty tasks array if no actionable task exists.\nMessage:\n' + text,
            context=self.db.get_setting("school_context", "")
        )
        if result and isinstance(result.get("tasks"), list):
            return [x for x in result["tasks"] if isinstance(x, dict) and x.get("title")]
        cues = ("امتحان", "تکلیف", "باید", "بخون", "بخوان", "حل کنم", "تحویل", "پروژه", "تمرین")
        pieces = re.split(r"[\n؛;۔]+|(?<=[.!؟?])\s+", text)
        found = []
        for part in pieces:
            p = part.strip(" -•\t")
            if len(p) > 6 and _contains(p, cues):
                found.append({"title": p[:180], "details": "", "priority": _priority(p), "due_at": ""})
        if not found and _contains(text, cues):
            found.append({"title": text[:180], "details": "", "priority": _priority(text), "due_at": ""})
        return found

    def _school_chat(self, text: str) -> str:
        if len(text) >= 240 and not self.db.get_setting("school_context", "").strip():
            self.db.set_setting("school_context", text)
            self.db.add_memory("school_profile", text)
            return "توضیحات و زمینه مدرسه‌ات را ذخیره کردم. از این به بعد تکالیف و امتحاناتی را که در همین چت می‌گویی، بدون فرم به Todo مرکزی اضافه می‌کنم."
        tasks = self._task_extraction(text)
        added, duplicates = [], []
        for item in tasks:
            task, created = self.db.add_task(
                str(item.get("title", text))[:240],
                str(item.get("details", "")),
                str(item.get("priority", _priority(text))),
                str(item.get("due_at", "")),
                "school",
            )
            (added if created else duplicates).append(task)
        if added:
            response = "موارد قابل انجام را به Todo اضافه کردم:\n" + "\n".join(
                f"• {t['title']} — {t['priority']}" for t in added
            )
            if duplicates:
                response += f"\n{len(duplicates)} مورد تکراری ثبت نشد."
            return response
        answer, _ = self.ai.complete([
            {"role": "system", "content": "تو دستیار مدرسه فارسی‌زبان هستی. متن بلند زمینه مدرسه کاربر را در نظر بگیر. اگر کاربر تکلیف یا امتحانی را بیان کرد، آن را به Todo منتقل کن. پاسخ کوتاه و روشن بده."},
            {"role": "user", "content": self.db.get_setting("school_context", "") + "\n\n" + text},
        ])
        return answer or "پیامت را ثبت کردم. برای استخراج خودکار تکالیف، مدل هوش مصنوعی را در Settings تنظیم کن؛ یا تکلیف را با عبارت مشخص‌تری بیان کن."

    def _goal_chat(self, text: str) -> str | None:
        raw = self.db.get_setting("goal_draft")
        draft = json.loads(raw) if raw else None
        start = _contains(text, ("میخوام بخرم", "می‌خوام بخرم", "قصد خرید", "هدف خرید", "میخوام تهیه", "می‌خواهم بخرم", "می‌خوام تهیه")) or (("میخوام" in text or "می‌خوام" in text or "می‌خواهم" in text) and ("بخرم" in text or "خرید کنم" in text))
        if not draft and not start:
            return None
        if not draft:
            draft = {"title": "", "url": "", "current_budget": "", "target_price": "", "notes": ""}
        if not draft["title"]:
            urls = _urls(text)
            without_url = text
            for u in urls:
                without_url = without_url.replace(u, "")
            title = re.sub(r"^(من\s*)?(می‌خوام|میخوام|می‌خواهم|قصد دارم)\s*", "", without_url).strip(" .،")
            if title and len(title) < 160:
                draft["title"] = title
        urls = _urls(text)
        if urls:
            draft["url"] = urls[0].rstrip(".,)")
        amounts = [x.replace(",", "").replace("٬", "").replace("٫", ".") for x in re.findall(r"\d[\d,٬٫.]*", text)]
        if amounts:
            if not draft["current_budget"]:
                draft["current_budget"] = amounts.pop(0)
            if not draft["target_price"] and amounts:
                draft["target_price"] = amounts[0]
            elif not draft["target_price"] and draft["current_budget"] and not start:
                draft["target_price"] = amounts[0]
        if len(text) > 100 and not draft["notes"]:
            draft["notes"] = text[:1000]
        if not draft["title"]:
            self.db.set_setting("goal_draft", json.dumps(draft, ensure_ascii=False))
            return "چه چیزی می‌خواهی بخری یا به چه هدفی برسی؟"
        missing = [k for k in ("url", "current_budget", "target_price") if not draft.get(k)]
        if missing:
            self.db.set_setting("goal_draft", json.dumps(draft, ensure_ascii=False))
            questions = {
                "url": "لینک محصول یا صفحه موردنظرت را بفرست.",
                "current_budget": "الان چقدر بودجه برای این هدف داری؟",
                "target_price": "قیمت هدف یا مبلغی که می‌خواهی برایش کنار بگذاری چقدر است؟",
            }
            return f"هدف «{draft['title']}» را ثبت موقت کردم.\n{questions[missing[0]]}"
        self.db.add_goal(draft["title"], draft["url"], draft["current_budget"], draft["target_price"], draft["notes"])
        self.db.add_memory("goal", json.dumps(draft, ensure_ascii=False))
        self.db.set_setting("goal_draft", "")
        return f"هدف «{draft['title']}» ذخیره شد. از این به بعد آن را در بخش Goals نگه می‌دارم."

    def chat(self, text: str, mode: str = "main") -> str:
        text = text.strip()
        if not text:
            return "پیامی دریافت نکردم."
        chat_key = "school" if mode == "school" else "main"
        self.db.save_message(chat_key, "user", text)
        if mode == "school":
            answer = self._school_chat(text)
        else:
            goal_answer = self._goal_chat(text)
            if goal_answer is not None:
                answer = goal_answer
            elif _contains(text, ("یادت باشه", "به خاطر بسپار", "یادداشت کن")):
                note = re.sub(r"^(یادت باشه|به خاطر بسپار|یادداشت کن)\s*[:：،-]?\s*", "", text).strip()
                self.remember(note or text, "personal")
                answer = "این مورد را در حافظه بلندمدت ذخیره کردم."
            elif _contains(text, ("کارام", "کارهای من", "لیست کار", "لیست تسک", "وضعیت تودو", "todo list", "کارهای امروز")):
                tasks = [t for t in self.db.list_tasks() if t["status"] != "done"][:20]
                answer = "کارهای باز تو، مرتب‌شده بر اساس اولویت:\n" + ("\n".join(f"• [{t['priority']}] {t['title']}" for t in tasks) if tasks else "فعلاً کاری در Todo نداری.")
            elif _contains(text, ("تسک", "todo", "کار جدید", "اضافه کن به کار")):
                answer = "عنوان کاری که باید انجام شود را واضح بنویس تا به Todo اضافه کنم."
                match = re.search(r"(?:اضافه کن به کار|کار جدید|تسک جدید)\s*[:：-]?\s*(.+)", text, re.I)
                if match:
                    task, created = self.db.add_task(match.group(1), priority=_priority(text), source="chat")
                    answer = ("به Todo اضافه شد: " if created else "این کار از قبل در Todo هست: ") + task["title"]
            else:
                messages = [
                    {"role": "system", "content": "تو Personal Agent شخصی کاربر هستی. فارسی پاسخ بده، دقیق و عملی باش. ابزارهای محلی شامل Todo، حافظه، School و Goals هستند. فقط وقتی اقدامی واقعاً انجام شده بگو انجام شد. اگر از وضعیت سرویس‌ها اطلاعی نداری ادعا نکن. اطلاعات زمینه را در نظر بگیر:\n" + self._context(text)},
                ]
                messages.extend({"role": m["role"], "content": m["content"]} for m in self.db.get_messages("main", 12)[:-1])
                messages.append({"role": "user", "content": text})
                answer, provider = self.ai.complete(messages)
                if not answer:
                    answer = "برای پاسخ هوشمند، یک API Key در Settings وارد کن یا Ollama را روی سیستم نصب و اجرا کن. حافظه و Todo محلی همچنان فعال هستند."
                elif provider:
                    self.db.set_setting("last_ai_provider", provider)
        self.db.save_message(chat_key, "assistant", answer)
        return answer

    def remember(self, text: str, category: str = "note"):
        self.db.add_memory(category, text)
