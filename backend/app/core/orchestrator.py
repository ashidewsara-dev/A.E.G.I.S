"""Receives text, decides between direct function / automation / AI, returns events.

respond() yields: {"type": "delta", "text"}, {"type": "final", "text", "provider", ...}
"""
import difflib
import re
import threading
from datetime import datetime

from ..automation import actions
from ..automation.permissions import DOMAIN, Pending, SENSITIVE
from ..database.models import Note, Task
from ..database.repositories import repo
from ..services import local_ai, openai_ai, processes, system_monitor
from ..services.base_ai import ProviderError
from ..websocket.manager import hub
from . import ai_intent
from .config import config
from .context_manager import Context
from .dates import extract_due
from .intent import Intent, detect


# A request to write something down that no command rule understood.
_UNSAVED = re.compile(r"^(?!(?:how|what|why|when|where|explain|tell)\b).*"
                      r"(?:\b(?:add|save|create|include|put|write)\b.*\b(?:notes?|knot|notch|tasks?)\b|^include that\b)", re.I)


def _spoken_due(due: datetime | None) -> str:
    return f", due {due:%A %d %B at %H:%M}" if due else ""


def _listing(rows, label: str, fmt) -> str:
    if not rows:
        return f"You have no {label}."
    more = f"\n…and {len(rows) - 5} more." if len(rows) > 5 else ""
    return f"You have {len(rows)} {label}:\n" + "\n".join(f"• {fmt(r)}." for r in rows[:5]) + more


class Orchestrator:
    def __init__(self):
        self.context = Context()
        self.pending = Pending()
        self.conversation_id: int | None = None
        self.last_note_id: int | None = None
        self.awaiting: str | None = None  # what the next sentence should contain
        self.draft_to = ""
        self.draft_text = ""

    def new_conversation(self):
        self.context.clear()
        self.awaiting = None
        self.conversation_id = None

    def _remember(self, role: str, text: str, provider: str | None, history: bool):
        self.context.add(role, text)
        if history:
            self.conversation_id = repo.add_message(self.conversation_id, role, text, provider)

    async def respond(self, text: str):
        settings = repo.get_settings()
        history = settings["history_enabled"]
        intent = detect(text)
        if self.awaiting:  # this sentence is the content that was asked for
            kind, self.awaiting = self.awaiting, None
            content = text.strip().rstrip(".?!")
            if intent.name == "cancel":
                intent = Intent("stop")
            elif intent.name == "chat" and content:
                intent = {"note": Intent("note_create", {"content": content}),
                          "task": Intent("task_create", {"title": content}),
                          "wa_who": Intent("whatsapp_send", {"who": content, "message": self.draft_text}),
                          "wa_message": Intent("whatsapp_send", {"who": self.draft_to, "message": content})}[kind]
        waiting = self.pending.latest()
        if intent.name in ("confirm", "cancel") and not waiting:
            intent = Intent("chat")
        elif waiting and intent.name not in ("confirm", "cancel"):
            self.pending.items.clear()  # a new request abandons the old confirmation

        # Built-in rules first (instant and offline); then ask OpenAI what was meant.
        if (intent.name == "chat" and settings["ai_mode"] != "local" and config.openai_api_key
                and ai_intent.LOOKS_LIKE_COMMAND.search(text)):
            model = settings["openai_model"] or config.openai_model
            intent = await ai_intent.interpret(self.context.items, text, model) or intent

        if intent.name != "chat":
            result = self.confirm(waiting, intent.name == "confirm") if intent.name in ("confirm", "cancel") \
                else self.direct(intent)
            if result is not None:
                self._remember("user", text, None, history)
                self._remember("assistant", result["text"], "system", history)
                yield {"type": "final", "provider": "system", **result}
                return

        if "whatsapp" in text.lower() and re.search(r"\b(send|message|tell)\b", text, re.I) \
                and not re.match(r"(how|what|why|can i)\b", text.strip(), re.I):
            reply = "I haven't sent anything. Say: send a message to, then the contact name, saying, then your message."
            self._remember("user", text, None, history)
            self._remember("assistant", reply, "system", history)
            yield {"type": "final", "provider": "system", "text": reply}
            return
        if _UNSAVED.search(text.strip()):  # never let the AI pretend it saved something
            reply = "I haven't saved anything. Say 'add a note', wait for my question, then say what to write."
            self._remember("user", text, None, history)
            self._remember("assistant", reply, "system", history)
            yield {"type": "final", "provider": "system", "text": reply}
            return

        async for event in self.ai(text, settings, history):
            yield event

    # ---------------- AI with fallback ----------------
    def _plan(self, settings: dict):
        cloud = (openai_ai, settings["openai_model"] or config.openai_model)
        local = (local_ai, settings["ollama_model"] or config.ollama_model)
        return {"online": [cloud], "local": [local], "hybrid": [cloud, local]}[settings["ai_mode"]]

    async def ai(self, text: str, settings: dict, history: bool):
        self._remember("user", text, None, history)
        errors: list[str] = []
        for provider, model in self._plan(settings):
            parts: list[str] = []
            yield {"type": "provider", "provider": provider.name}
            try:
                async for chunk in provider.stream(self.context.messages(), model):
                    parts.append(chunk)
                    yield {"type": "delta", "text": chunk, "provider": provider.name}
                if not parts:
                    raise ProviderError("The model returned an empty answer.")
            except ProviderError as error:
                errors.append(str(error))
                if parts or not error.recoverable:  # never splice two different answers
                    break
                continue
            answer = "".join(parts)
            self._remember("assistant", answer, provider.name, history)
            yield {"type": "final", "text": answer, "provider": provider.name,
                   "notice": f"Fell back to the local model: {errors[0]}" if errors else ""}
            return
        yield {"type": "final", "provider": "system", "error": True, "text": " ".join(errors)}

    # ---------------- confirmations ----------------
    def ask(self, description: str, run) -> dict:
        key = self.pending.add(description, run)
        return {"text": f"Do you want me to {description}? Say confirm or cancel.", "confirmation_id": key}

    def confirm(self, key: str, approve: bool) -> dict:
        entry = self.pending.take(key)
        if not entry:
            return {"text": "That confirmation has expired.", "error": True}
        _, description, run = entry
        if not approve:
            repo.log_action(description, "cancelled")
            return {"text": "Cancelled."}
        return run()

    def execute(self, action: str, value: str = "") -> dict:
        def run() -> dict:
            try:
                message = actions.run(action, value)
            except actions.ActionError as error:
                repo.log_action(f"{action}:{value}", "failed")
                return {"text": str(error), "error": True}
            repo.log_action(f"{action}:{value}", "success")
            return {"text": message}

        if action in SENSITIVE:
            what = "lock your computer" if action == "lock" else f"open the website {value}"
            return self.ask(what, run)
        return run()

    # ---------------- direct functions ----------------
    def direct(self, intent: Intent) -> dict | None:
        """Return None to hand the sentence to the AI instead."""
        name, args = intent.name, intent.args
        now = datetime.now()
        say = lambda t, **kw: {"text": t, **kw}

        if name == "stop":
            return say("Okay.")
        if name == "time":
            return say(f"It is {now:%H:%M}.")
        if name == "date":
            return say(f"Today is {now:%A, %d %B %Y}.")
        if name == "system_info":
            s = system_monitor.snapshot()
            what = args.get("what", "system").lower()
            ram = f"Memory is {s['ram_percent']}% used ({s['ram_used_gb']} of {s['ram_total_gb']} GB)."
            cpu = f"CPU usage is {s['cpu_percent']}%."
            disk = f"You have {s['disk_free_gb']} GB of disk space free."
            battery = f"Battery is at {s['battery_percent']}%." if s["battery_percent"] is not None \
                else "Battery information is not available."
            return say({"memory": ram, "ram": ram, "cpu": cpu, "disk": disk,
                        "battery": battery}.get(what, f"{cpu} {ram} {disk}"))

        if name == "ask_content":
            self.awaiting = args["kind"].lower()
            return say(f"What should the {self.awaiting} say?")
        if name == "note_create":
            content = args["content"]
            row = repo.create(Note, title=content[:60], content=content)
            self.last_note_id = row.note_id
            return say(f"Note saved: {content}", changed="notes")
        if name in ("note_list", "note_search"):
            query = args.get("a") or args.get("b") or ""
            if query.lower() in ("recent", "latest", "my", "all"):
                query = ""
            rows = repo.notes(query)
            self.last_note_id = rows[0].note_id if rows else None
            label = f"notes matching {query}" if query else "notes"
            return say(_listing(rows, label, lambda n: n.title))
        if name == "note_delete":
            if args.get("this"):
                row = repo.get(Note, self.last_note_id) if self.last_note_id else None
                rows = [row] if row else []
            else:
                rows = repo.notes(args["q"])
            return self._delete(Note, "note", rows, "note_id")

        if name == "task_create":
            title, due = extract_due(args["title"], now)
            if not title:
                return say("What should the task be?")
            word = args.get("p1", "").lower()
            priority = "high" if word in ("high", "urgent") else "low" if word == "low" else "normal"
            repo.create(Task, title=title, due_at=due, priority=priority)
            return say(f"Task added: {title}{_spoken_due(due)}.", changed="tasks")
        if name == "task_list":
            view = args.get("view", "pending").strip().lower()
            view = "completed" if view == "done" else view
            return say(_listing(repo.tasks(view), f"{view} tasks", lambda t: t.title + _spoken_due(t.due_at)))
        if name == "task_search":
            return say(_listing(repo.tasks("all", args["q"]), "matching tasks", lambda t: f"{t.title} ({t.status})"))
        if name in ("task_complete", "task_delete"):
            query = args.get("q") or args.get("a") or args.get("b")
            rows = repo.tasks("pending" if name == "task_complete" else "all", query)
            if name == "task_delete":
                return self._delete(Task, "task", rows, "task_id")
            if len(rows) != 1:
                return self._ambiguous("task", query, rows)
            repo.update(Task, rows[0].task_id, status="completed")
            return say(f"Marked '{rows[0].title}' as completed.", changed="tasks")

        if name == "processes":
            rows = processes.listing(5)
            if not rows:
                return say("I found no apps that can be closed.")
            return say("Using the most memory:\n" + "\n".join(f"• {r['name']}: {r['memory_mb']} MB." for r in rows))
        if name == "optimize":
            return self._optimize()
        if name == "app_close":
            return self._close(args["name"], bool(args.get("force")))
        if name == "whatsapp_send":
            return self._whatsapp(args.get("who", ""), args.get("message", ""))
        if name == "whatsapp_open":
            who, number = self._contact(args["who"])
            if not number:
                return self._no_contact(args["who"])
            return self.execute("whatsapp_open", number)
        if name == "search_images":
            return self.execute("search_images", args.get("query", ""))
        if name == "search_google":
            return self.execute("search_google", args["query"])
        if name == "open_folder":
            return self.execute("open_folder", args["name"].lower().replace("a.e.g.i.s.", "aegis")
                                .replace("a.e.g.i.s", "aegis"))
        if name == "open":
            target = args["name"].lower()
            if target in actions.SITES:
                return self.execute("open_site", target)
            if target in actions.APPS:
                return self.execute("open_app", target)
            if DOMAIN.match(target):
                return self.execute("open_domain", target)
            if args["verb"].lower() == "start":
                return None  # "start a story ..." is a request for the AI
            return say(f"I can't open {target}. It is not on my approved list.", error=True)
        if name == "media":
            return self.execute("media", args["cmd"].lower())
        if name == "lock":
            return self.execute("lock")
        return None

    def _whatsapp(self, who: str, message: str) -> dict:
        if not who:
            self.awaiting, self.draft_text = "wa_who", message
            return {"text": "Who should I send it to?"}
        found, number = self._contact(who)
        if not number:
            return self._no_contact(who)
        who = found
        if not message:
            self.awaiting, self.draft_to = "wa_message", who
            return {"text": f"What should the message to {who} say?"}

        def deliver():
            try:
                result, failed = actions.send_whatsapp(number, message), False
            except actions.ActionError as error:
                result, failed = str(error), True
            repo.log_action("whatsapp_send", "failed" if failed else "send_pressed")
            hub.publish("final", provider="system", text=result, error=failed)

        def run() -> dict:
            threading.Thread(target=deliver, daemon=True).start()
            return {"text": "Opening WhatsApp."}

        return self.ask(f"send this WhatsApp message to {who}: \u201c{message}\u201d", run)

    def _close_now(self, app: str, force: bool) -> tuple[bool, str]:
        done, message = processes.close(app, force)
        repo.log_action(f"{'force_' if force else ''}close:{app}", "success" if done else "failed")
        return done, message

    def _close(self, spoken: str, force: bool) -> dict:
        app = processes.find(spoken)
        if not app:
            return {"text": f"{spoken} is not running, or it is protected.", "error": True}

        def run() -> dict:
            done, message = self._close_now(app, force)
            return {"text": message, "error": not done}

        warning = f"force close {app}. Unsaved work will be lost" if force else f"close {app}"
        if app in processes.BROWSERS:
            warning += ". This may also close my dashboard"
        return self.ask(warning, run)

    def _optimize(self) -> dict:
        before = system_monitor.snapshot()["ram_percent"]
        unloaded = processes.unload_local_models()
        report = f"Memory is {before}% used."
        if unloaded:
            report += " I released the local AI model from memory."
        heavy = [r for r in processes.listing(20)
                 if r["has_window"] and r["name"] not in processes.BROWSERS and r["memory_mb"] >= 150][:3]
        if not heavy:
            return {"text": report + " I found no large apps that are worth closing."}
        names = [r["name"] for r in heavy]

        def run() -> dict:
            closed = [n for n in names if self._close_now(n, False)[0]]
            left = [n for n in names if n not in closed]
            after = system_monitor.snapshot()["ram_percent"]
            text = f"Closed {', '.join(closed) or 'nothing'}. Memory is now {after}% used."
            return {"text": text + (f" Still open: {', '.join(left)}." if left else "")}

        listed = ", ".join(f"{r['name']} ({r['memory_mb']} MB)" for r in heavy)
        result = self.ask(f"close {listed}", run)
        result["text"] = f"{report} {result['text']}"
        return result

    def _contact(self, who: str) -> tuple[str, str | None]:
        """Exact name, else a close one (speech often misspells). The confirmation shows which."""
        book = actions.contacts()
        key = who.strip().lower()
        if key not in book:
            close = difflib.get_close_matches(key, book, n=2, cutoff=0.75)
            key = close[0] if len(close) == 1 else key
        return key, book.get(key)

    def _no_contact(self, who: str) -> dict:
        problem = actions.contacts_problem()
        return {"text": problem or f"I have no number for {who}. Add it to backend/data/contacts.json. "
                                   "Nothing was sent.", "error": True}

    def _ambiguous(self, kind: str, query: str | None, rows) -> dict:
        if not rows:
            return {"text": f"I couldn't find that {kind}." if not query else f"I found no {kind} matching {query}.",
                    "error": True}
        names = "; ".join(r.title for r in rows[:4])
        return {"text": f"Several {kind}s match: {names}. Please be more specific."}

    def _delete(self, model, kind: str, rows, id_field: str) -> dict:
        if len(rows) != 1:
            return self._ambiguous(kind, None, rows)
        row_id, title = getattr(rows[0], id_field), rows[0].title

        def run() -> dict:
            done = repo.remove(model, row_id)
            repo.log_action(f"delete_{kind}", "success" if done else "failed")
            return {"text": f"Deleted the {kind}." if done else f"That {kind} no longer exists.",
                    "changed": f"{kind}s"}

        return self.ask(f"delete the {kind} '{title}'", run)
