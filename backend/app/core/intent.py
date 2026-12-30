"""Deterministic intent recognition. Anything unmatched goes to the AI provider."""
import re
from dataclasses import dataclass, field


@dataclass
class Intent:
    name: str  # "chat" means: send to the AI
    args: dict = field(default_factory=dict)


_POLITE = re.compile(r"^(?:(?:hey |ok |okay )?(?:aegis|a\.e\.g\.i\.s\.?)[, ]+)?"
                     r"(?:(?:can|could|would|will) you (?:please )?|please |kindly |i (?:want|need) (?:you )?to |i(?:'d| would) like (?:you )?to )*", re.I)

# Order matters: first match wins. Every pattern is anchored to the whole sentence.
_RULES: list[tuple[str, str]] = [
    ("stop", r"(?:stop|be quiet|stop talking|shut up|silence)"),
    ("confirm", r"(?:yes|yes please|confirm|yes,? (?:do it|delete it)|go ahead)"),
    ("cancel", r"(?:no|cancel|never ?mind|don'?t(?: do it)?)"),
    ("time", r"(?:what(?:'s| is) the time(?: now)?|what time is it(?: now)?|tell me the time)"),
    ("date", r"(?:what(?:'s| is) (?:the |today'?s )?date(?: today)?|what day is (?:it|today)(?: today)?)"),
    ("system_info", r"(?:(?:show|check|what(?:'s| is))(?: me)?(?: my| the)? (?:system(?:'s)? )?"
                    r"(?P<what>memory|ram|cpu|disk|battery|system)(?: space)?(?: usage| status| information| info)?"
                    r"|system (?:status|information|info))"),
    ("ask_content", r"(?:add|create|make|take|save)(?: a| an| one)?(?: new)? (?P<kind>note|task)s?(?: for me)?(?: about (?:me|myself))?"),
    ("note_list", r"(?:open|read|show)(?: me)? (?:that|this|the last) notes?"),
    ("note_create", r"(?:add|save|put) (?P<content>.+?) (?:to|in|into) (?:my |the )?notes?"),
    ("task_create", r"(?:add|save|put) (?P<title>.+?) (?:to|in|into) (?:my |the )?(?:tasks?(?: list)?|to-?do list)"),
    ("note_create", r"(?:add|create|make|take|save)(?: a| an)?(?: new)? note ?[,:.;-] ?(?P<content>.+)"),
    ("task_create", r"(?:add|create|make)(?: a| an)?(?: new)? task ?[,:.;-] ?(?P<title>.+)"),
    ("note_create", r"(?:remember that|(?:save|create|add|make|take) (?:a |an )?(?:new )?note(?: that| about| saying|:)?|note that) (?P<content>.+)"),
    ("note_create", r"(?:save|remember) this note:? (?P<content>.+)"),
    ("note_list", r"(?:show|list|read|open)(?: me)?(?: my| all(?: my)?)?(?: recent| latest)? notes"),
    ("note_search", r"(?:find|search|show)(?: me)?(?: my)? (?:notes? (?:about|on|for|containing) (?P<a>.+)|(?P<b>[\w ]+?) notes?)"),
    ("note_search", r"search (?:my )?notes (?:for )?(?P<a>.+)"),
    ("note_delete", r"(?:delete|remove) (?:(?P<this>this|that|the last) note|(?:the |my )?note (?:about |on |called )?(?P<q>.+))"),
    ("task_create", r"(?:(?:add|create|make)(?: a| me a)?(?: new)?(?P<p1> high| low| urgent)?(?: priority)? task(?: to|:)?|remind me to) (?P<title>.+)"),
    ("task_list", r"(?:show|list|read|what are)(?: me)?(?: my| the| all(?: my)?)?(?: (?P<view>pending|completed|overdue|done))? tasks"),
    ("task_list", r"(?:what(?:'s| is)(?P<view> overdue)|what do i have to do)"),
    ("task_search", r"(?:find|search)(?: for)?(?: my)? tasks? (?:about |for )?(?P<q>.+)"),
    ("task_complete", r"(?:mark|set) (?:my |the )?(?P<q>.+?) (?:task )?(?:as )?(?:completed?|done|finished)"),
    ("task_complete", r"(?:complete|finish|tick off) (?:my |the )?task (?P<q>.+)"),
    ("task_delete", r"(?:delete|remove) (?:the |my )?(?:task (?P<a>.+)|(?P<b>.+?) task)"),
    ("search_google", r"(?:search google|google|search the web)(?: for)? (?P<query>.+)"),
    ("open_folder", r"open (?:my |the )?(?P<name>.+?) folder"),
    ("open", r"(?P<verb>open|launch|start)(?: up)? (?:the |google (?=chrome))?(?P<name>[\w.+ -]{2,40}?)(?: app| website)?"),
    ("media", r"(?P<cmd>pause|play|resume|next|previous|mute|unmute)(?: the)?(?: music| video| song| track| media| sound)?"),
    ("media", r"(?:turn )?(?:the )?volume (?P<cmd>up|down)"),
    ("lock", r"lock (?:my |the )?(?:computer|laptop|screen|pc)"),
]
_BROWSER = r"(?:(?:open |go to )(?:google chrome|google|microsoft edge|edge|chrome|the browser),? and )?"
_WA = r"(?:open whatsapp,? (?:and )?)?"
_SEND = r"(?:send (?:a |an |the |my |this )?(?:whatsapp )?(?:message|whatsapp)|message|text|whatsapp)"

# Checked before the general rules.
_FIRST = [
    ("processes", r"(?:show|list|check)(?: me)?(?: the| my| all)? (?:running (?:tasks|apps|applications|programs|processes)|task manager)"),
    ("processes", r"what(?:'s| is) (?:using|taking|eating)(?: up)?(?: all)?(?: the| my)? (?:ram|memory)"),
    ("optimize", r"(?:optimi[sz]e|clean(?: up)?|boost|speed up|free(?: up)?)(?: the| my| some)? (?:ram|memory|laptop|computer|system|pc)(?: usage)?"),
    ("app_close", r"(?P<force>force[ -])?(?:close|kill|quit|terminate|end)(?: the)? (?P<name>(?!my\b)[\w .+-]{2,40}?)(?: app| application| process| task)?"),
    ("app_close", r"(?P<force>force )?stop(?: the)? (?P<name>[\w .+-]{2,40}?) (?:app|application|process|task)"),
    ("whatsapp_send", r"open (?P<who>[\w ]+?)(?:'s)? (?:whatsapp )?chat,? (?:and )?(?:send|say|type)(?: a| the)?(?: message)?(?: in \w+)?(?: saying)?[,:]? (?P<message>.+)"),
    ("whatsapp_open", r"open (?P<who>[\w ]+?)(?:'s)? (?:whatsapp )?chat"),
    ("whatsapp_send", _WA + _SEND + r" (?:to )?(?P<who>[\w ]+?)(?: on whatsapp)?(?:,? (?:saying|that says|telling (?:him|her|them))[,:]? |\s?[:,] ?)(?P<message>.+)"),
    ("whatsapp_send", _WA + r"(?:send (?:a |an |the |my |this )?(?:whatsapp )?(?:message|whatsapp))(?: to (?P<who>[\w ]+?))?(?: on whatsapp)?"),
    ("whatsapp_send", _WA + r"send (?P<message>.+?) to (?P<who>[\w ]+?) on whatsapp"),
    ("whatsapp_send", r"open whatsapp,? (?:and )?send (?P<message>.+?)(?: message)? to (?P<who>[\w ]+?)(?: on whatsapp)?"),
    ("whatsapp_send", r"open whatsapp,? (?:and )?send (?P<message>.+)"),
    ("search_images", _BROWSER + r"(?:search|find|show)(?: me)?(?: google| the web)?(?: for)? (?:images|pictures|photos)(?: (?:of|for|about) (?P<query>.+?))?(?: (?:in|on|using) (?:microsoft )?edge)?"),
    ("search_google", _BROWSER + r"(?:search google|google|search the web|search edge|search)(?: for)? (?P<query>(?!my\b).+?)(?: (?:in|on|using) (?:microsoft )?edge)?"),
]
_RULES = _FIRST + _RULES
_COMPILED = [(name, re.compile(rf"^{pattern}$", re.I)) for name, pattern in _RULES]


# What speech recognition tends to write instead of "note".
_MISHEARD = re.compile(r"\b(add|create|make|take|save|open|show|read|delete|find|that|this|my)((?: a| an| the| my)?(?: new)?) (?:knot|notch|nod)(e?s)?\b", re.I)


def fix_mishearing(text: str) -> str:
    """Correct "knot"/"notch" where a note was clearly meant."""
    text = re.sub(r"^(?:at|had) (?=a (?:knot|notch|note)\b)", "add ", text, flags=re.I)
    return _MISHEARD.sub(lambda m: f"{m[1]}{m[2]} note{'s' if m[3] else ''}", text)


def detect(text: str) -> Intent:
    cleaned = re.sub(r"\s+", " ", text.strip().replace("’", "'"))
    cleaned = re.sub(r"^(?:(?:uh|um|so|okay|ok)\b[, ]*)+", "", cleaned, flags=re.I)
    cleaned = _POLITE.sub("", cleaned).strip(" ?!.,")
    cleaned = fix_mishearing(cleaned)
    cleaned = re.sub(r"^and (?=(?:a )?note that\b)", "add ", cleaned, flags=re.I)
    cleaned = re.sub(r",? please$", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(open|on|send a|send) what(?:'?s)? ?(?:app|up)\b", r"\1 whatsapp", cleaned, flags=re.I)
    for name, pattern in _COMPILED:
        match = pattern.match(cleaned)
        if match:
            return Intent(name, {k: v.strip() for k, v in match.groupdict().items() if v})
    return Intent("chat")
