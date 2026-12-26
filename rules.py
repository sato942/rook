# SPDX-License-Identifier: AGPL-3.0-only
"""Per-group rules. No URL requests, file transfers or third-party classifiers."""
from collections import defaultdict, deque
from dataclasses import dataclass
from difflib import SequenceMatcher
import json
import re
import time
import unicodedata
from urllib.parse import urlsplit

from disguises import Disguises


class ReviewError(Exception):
    """A safe, actionable error that can be shown in the browser."""


DEFAULTS = {
    "words": [], "words_action": "review", "word_disguises": "review", "word_block_for": 3600,
    "allowed": [], "blocked": [], "only": False, "sites_action": "review",
    "lure_action": "review", "sites_block_for": 3600,
    "limit": 0, "seconds": 30, "rate_action": "review", "rate_block_for": 3600,
    "hours": 0, "new_links": True, "new_files": True, "new_action": "review", "new_block_for": 3600,
    "protect_staff": True, "reserved_names": [], "name_disguises": "review", "name_action": "ban",
    "name_grace": 600, "name_block_for": -1,
    "images": "off", "files": "off", "extensions": [], "max_mb": 0, "file_action": "review",
    "media_block_for": 3600, "flood": "remove", "repeat_action": "review", "flood_block_for": 3600,
    "similar_action": "off", "similar_block_for": 3600,
    "raid": 0, "raid_action": "review", "raid_block_for": 3600,
    "escalate": False, "kick": False, "ban_for": 3600, "expire_days": 0,
}
DURATIONS = {300: "5 minutes", 3600: "1 hour", 86400: "1 day", 604800: "7 days", 0: "Permanent"}
POST_ACTIONS = {"off": "Off", "review": "Review", "warn": "Warn", "remove": "Remove",
                "remove_warn": "Remove + Warn", "remove_strike": "Remove + Strike", "remove_block": "Remove + Block"}
ACTION_PRIORITY = {action: index for index, action in enumerate(POST_ACTIONS)}
RULE_KEYS = {"disguised": "words", "site": "sites", "link": "lure", "repeat": "flood"}
RULE_LABELS = {
    "words": "Blocked words", "disguised": "Disguised spelling", "site": "Domain rule",
    "link": "Suspicious links", "rate": "Message limit", "new": "New members",
    "raid": "Raid protection", "media": "Images & files", "similar": "Similar messages",
    "flood": "Repeated links", "repeat": "Repeated text",
}
NAME_ACTIONS = {"off": "Off", "review": "Review", "warn": "Warn in group", "ban": "Block posting",
                "warn_ban": "Warn then block", "kick": "Remove member"}
REMOVALS = {"remove", "remove_warn", "remove_strike", "remove_block"}
NAME_RULES = ("protect_staff", "reserved_names", "name_disguises", "name_action", "name_grace", "name_block_for")


def block_length(seconds):
    if seconds == -1:
        return "until renamed"
    return "for " + DURATIONS[seconds] if seconds else "until lifted"


def post_duration(config, kind):
    rule = RULE_KEYS.get(kind, kind)
    section = {"words": "word", "lure": "sites"}.get(rule, rule)
    return config[section + "_block_for"]


def plan(config, action, *, names=False, kind="words"):
    if action in ("review", "off"):
        return ""
    title = (NAME_ACTIONS if names else POST_ACTIONS)[action] + " in Live"
    if action == "remove_block":
        return title + " · " + block_length(post_duration(config, kind))
    if action in ("ban", "warn_ban"):
        if action == "warn_ban":
            title += f" · {config['name_grace'] // 60} min to rename"
        title += " · " + block_length(config["name_block_for"])
    return title


ATTACHMENTS = {"image", "file", "video", "voice"}
POSTS = ATTACHMENTS | {"text", "link", "chat"}
DOMAIN = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
WEB = re.compile(r"(?i)(?:https?://[^\s<>]+|(?<![\w@.-])(?:[\w-]+\.)+(?:xn--[\w-]+|[^\W\d_]{2,63})(?![\w-]|\.\w))")


def clean(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Cf").split())


def hostname(value):
    try:
        if "://" not in value:
            value = "//" + value
        host = (urlsplit(value).hostname or "").rstrip(".").encode("idna").decode().lower()
        return host if len(host) <= 253 and DOMAIN.fullmatch(host) else None
    except (UnicodeError, ValueError):
        return None


def needs_admin(config):
    return config.get("kick") or ("kick" in (config.get("name_action"), config.get("name_disguises")) and
                                  (config.get("protect_staff", True) or bool(config.get("reserved_names"))))


def migrate(raw):
    raw = raw.copy()
    if "similar" in raw:
        old = raw.pop("similar")
        if type(old) is not bool:
            raise ReviewError("Check the similar message setting.")
        raw.setdefault("similar_action", "review" if old else "off")
    for key in ("images", "files"):
        if raw.get(key) == "allow":
            raw[key] = "off"
    if "lookalikes" in raw:
        old = raw.pop("lookalikes")
        if type(old) is not bool:
            raise ReviewError("Check the name protection setting.")
        raw["name_disguises"] = "review" if old else "off"
    # Previously "Enforce" inherited the exact match action. Copy it once.
    for key, exact in (("word_disguises", "words_action"), ("name_disguises", "name_action")):
        if raw.get(key) == "enforce":
            raw[key] = raw.get(exact, DEFAULTS[exact])
    return raw


def validate(raw):
    if not isinstance(raw, dict):
        raise ReviewError("Check your rule settings.")
    raw = migrate(raw)
    if raw.keys() - DEFAULTS.keys():
        raise ReviewError("Unknown rule. Refresh and try again.")
    result = {**DEFAULTS, **raw}
    bounds = {"limit": (0, 200), "seconds": (1, 300), "hours": (0, 720), "max_mb": (0, 10240),
              "raid": (0,200), "expire_days": (0,365), "ban_for": (300,604800)}
    for key, default in DEFAULTS.items():
        val = result[key]
        if type(val) is not type(default):
            raise ReviewError("Check your rule settings.")
        if key in bounds:
            lo, hi = bounds[key]
            if not lo <= val <= hi:
                raise ReviewError(f"Choose a value from {lo} to {hi}.")
        elif isinstance(default, str):
            modes = NAME_ACTIONS if key in ("name_action", "name_disguises") else POST_ACTIONS
            if val not in modes:
                raise ReviewError("Choose a valid action.")
        elif isinstance(default, list):
            if len(val) > 150:
                raise ReviewError("Use up to 150 entries per list.")
            entries = []
            for item in val:
                if not isinstance(item, str) or len(item) > 253:
                    raise ReviewError("Keep each entry under 254 characters.")
                if key == "reserved_names":
                    item = item.strip()
                    if any(unicodedata.category(ch) in {"Cc", "Cs"} for ch in item):
                        raise ReviewError("Enter one reserved name per line.")
                    if not clean(item):
                        continue
                else:
                    item = clean(item)
                if not item:
                    continue
                if key in ("allowed", "blocked"):
                    if any(c in item for c in "/:@?#*\\ "):
                        raise ReviewError("Enter domains only, like example.com.")
                    item = hostname(item)
                    if not item:
                        raise ReviewError("Check the domain names.")
                if key == "extensions":
                    item = item.lstrip(".")
                    if not re.fullmatch(r"[a-z0-9]{1,15}", item):
                        raise ReviewError("Enter file types like zip or exe.")
                if item not in entries:
                    entries.append(item)
            result[key] = entries
    if (any(key.endswith("_block_for") and key != "name_block_for" and value not in DURATIONS
            for key, value in result.items()) or result["name_block_for"] not in (*DURATIONS, -1)
            or result["name_grace"] not in (300, 600, 900, 1800, 3600)):
        raise ReviewError("Choose a valid rename deadline and block duration.")
    if result["raid"]==1:
        raise ReviewError("Set at least two joins or 0 to switch off.")
    if result["ban_for"] not in (300,3600,86400,604800) or (result["kick"] and not result["escalate"]):
        raise ReviewError("Check escalation settings.")
    if set(result["blocked"]) & set(result["allowed"]):
        raise ReviewError("A domain can’t be both allowed and blocked.")
    if result["sites_action"] != "off" and result["only"] and not result["allowed"]:
        raise ReviewError("Add at least one allowed domain.")
    if result["new_action"] != "off" and result["hours"] and not (result["new_files"] or result["new_links"]):
        raise ReviewError("Choose links or attachments for new members.")
    return result


def domains(item):
    content = item["content"]["msgContent"]
    candidates = [m.group().rstrip(".,!?;:…،؛؟)]}>'\"") for m in WEB.finditer(clean(content.get("text", "")))]
    candidates.append((content.get("preview") or {}).get("uri"))
    candidates.append((content.get("chatLink") or {}).get("connLink"))
    for fragment in item.get("formattedText") or ():
        fmt = fragment.get("format") or {}
        candidates.append(fmt.get("linkUri") or fmt.get("simplexUri"))
    return {h for value in candidates if value and (h := hostname(value))}


def listed(host, names):
    return any(host == n or host.endswith("." + n) for n in names)


def description(item):
    content = item["content"]["msgContent"]
    text = content.get("text", "").strip()
    kind = content["type"]
    if kind not in ATTACHMENTS:
        return text
    file = item.get("file") or {}
    fields = [kind.capitalize(), file.get("fileName", "")]
    if file.get("fileSize") is not None:
        size = file["fileSize"]
        fields.append(f"{size/1048576:.1f} MB" if size >= 1048576 else f"{max(1, round(size/1024))} KB")
    return " · ".join(s for s in fields if s) + ("\n" + text if text else "")


def signature(item):
    """Bind a removal to the reviewed content and attachment, never to the local path."""
    content = item["content"]["msgContent"]
    if content["type"] == "text" and not item.get("formattedText"):
        return content.get("text", "").strip()
    file = item.get("file") or {}
    return json.dumps([content, item.get("formattedText"), file.get("fileId"),
                       file.get("fileName"), file.get("fileSize")], sort_keys=True)


@dataclass(frozen=True)
class Match:
    kind: str
    reason: str
    action: str
    label: str = ""

    def priority(self, config):
        duration = 0
        if self.action == "remove_block":
            # Zero means until lifted, longer than every timed block.
            duration = post_duration(config, self.kind) or float("inf")
        return ACTION_PRIORITY[self.action], duration

    def summary(self, config):
        action = POST_ACTIONS[self.action]
        if self.action == "remove_block":
            seconds = post_duration(config, self.kind)
            action += " · " + (DURATIONS[seconds] if seconds else "Until lifted")
        return {"rule": self.label or RULE_LABELS[self.kind], "action": action, "reason": self.reason}


class BlockedWords:
    def __init__(self, config):
        self.action = config["words_action"]
        self.mode = config["word_disguises"]
        self.phrases = []
        for phrase in config["words"]:
            # Keep literal punctuation and whole-word boundaries for standard matches.
            pat = (r"(?<!\w)" if phrase[0].isalnum() else "") + re.escape(phrase)
            if phrase[-1].isalnum():
                pat += r"(?!\w)"
            self.phrases.append((phrase, re.compile(pat)))
        self.disguises = Disguises(config["words"]) if self.mode != "off" else None

    def check(self, *fields):
        # Never reclassify a literal as a disguise, even when exact matches are off.
        standard = [" ".join(unicodedata.normalize("NFC", s).casefold().split()) for s in fields]
        hits = []
        for phrase, pattern in self.phrases:
            if any(pattern.search(s) for s in standard):
                if not hits and self.action != "off":
                    hits.append(Match("words", f"Blocked phrase “{phrase}”", self.action))
                if not self.disguises:
                    return hits
                standard = [pattern.sub("\n", s) for s in standard]
        if self.disguises:
            matches = [hit for field in standard for s in field.split("\n") if (hit := self.disguises.find(s))]
            if matches:
                hit = max(matches, key=lambda m: m.clear)
                action = self.mode if hit.clear else "review"
                note = " Review only." if action == "review" else ""
                hits.append(Match("disguised", f"Resembles “{hit.target}”. {hit.detail}.{note}", action))
        return hits


class Rules:
    def __init__(self, db):
        self.db = db
        self.rates = defaultdict(deque)
        self.variants = defaultdict(lambda: deque(maxlen=10))
        self.joins = defaultdict(dict)
        self.raids = {}
        db.executescript("""
            CREATE TABLE IF NOT EXISTS policies (
                gid INTEGER PRIMARY KEY, config TEXT NOT NULL, revision INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS arrivals (
                gid INTEGER, mid INTEGER, joined REAL, PRIMARY KEY(gid, mid)
            );
        """)
        self.saved = {row["gid"]: (migrate(json.loads(row["config"])), row["revision"])
                      for row in db.execute("SELECT * FROM policies")}
        self.blocked_words = {}

    def get(self, gid):
        config, revision = self.saved.get(gid, ({}, 0))
        return {**DEFAULTS, **config}, revision

    def save(self, gid, raw, revision):
        if revision != self.get(gid)[1]:
            raise ReviewError("Rules changed in another tab. Open them again.")
        config = validate(raw)
        self.db.execute("INSERT OR REPLACE INTO policies VALUES (?,?,?)",
                        (gid, json.dumps(config), revision + 1))
        before = self.get(gid)[0]
        if before["raid"] != config["raid"] or "off" in (before["raid_action"], config["raid_action"]):
            self.joins.pop(gid,None)
            self.raids.pop(gid,None)
        self.saved[gid] = config, revision + 1
        self.blocked_words.pop(gid, None)
        self.reset(gid)

    def reset(self, gid, mid=None):
        for store in (self.rates,self.variants):
            for key in list(store):
                if key[0]==gid and (mid is None or key[1]==mid):
                    del store[key]

    def joined(self, gid, mid, when, now=None):
        cur=self.db.execute("INSERT OR IGNORE INTO arrivals VALUES (?,?,?)", (gid, mid, when))
        config = self.get(gid)[0]
        threshold = config["raid"] if config["raid_action"] != "off" else 0
        now=time.time() if now is None else now
        if not threshold or not cur.rowcount or not now-60<=when<=now+2:
            return False
        window=self.joins[gid]
        for m,t in list(window.items()):
            if t<=now-60:
                del window[m]
        window[mid]=when
        if len(window)<threshold:
            return False
        start=self.raids.get(gid,0)<=now
        self.raids[gid]=now+600
        return start

    def similar(self,gid,mid,iid,text,sent,now,armed):
        if self.get(gid)[0]["similar_action"] == "off" or not max(now-60,armed)<=sent<=now+2:
            return False
        normalized=" ".join(re.findall(r"\w+",clean(text[:600])))
        if len(normalized)<20:
            return False
        recent=self.variants[gid,mid]
        if any(i==iid for _,i,_ in recent):
            return False
        matcher=SequenceMatcher(None,"",normalized)
        matches=[]
        for t,_,other in recent:
            if t<now-60:
                continue
            matcher.set_seq1(other)
            if matcher.quick_ratio()>=.86 and matcher.ratio()>=.86:
                matches.append(other)
        recent.append((sent,iid,normalized))
        return len(matches)>=2 and any(x!=normalized for x in matches)

    def prune(self, now):
        self.db.execute("DELETE FROM arrivals WHERE joined < ?", (now - 720 * 3600,))
        for key,events in list(self.variants.items()):
            if not events or events[-1][0]<now-60:
                del self.variants[key]
        for gid,until in list(self.raids.items()):
            if until<=now:
                self.raids.pop(gid)
        for key, events in list(self.rates.items()):
            if not events or events[-1][0] < now - 300:
                del self.rates[key]

    def check(self, gid, mid, item, sent, now, armed=0, skips=()):
        config, _ = self.get(gid)
        content = item["content"]["msgContent"]
        kind = content["type"]
        file = item.get("file") or {}
        name = clean(file.get("fileName", ""))
        hosts = domains(item)
        hits = []
        if config["words"] and "words" not in skips:
            if gid not in self.blocked_words:
                self.blocked_words[gid] = BlockedWords(config)
            hits.extend(self.blocked_words[gid].check(content.get("text", ""), file.get("fileName", "")))
        for host in sorted(hosts):
            if listed(host, config["blocked"]):
                hits.append(Match("site", f"Blocked domain · {host}", config["sites_action"]))
                break
            if config["only"] and not listed(host, config["allowed"]):
                hits.append(Match("site", f"Outside the allowed list · {host}", config["sites_action"]))
                break

        # A trusted domain exempts link heuristics only. Other rules still apply.
        trusted = bool(hosts) and all(listed(h, config["allowed"]) and not listed(h, config["blocked"])
                                      for h in hosts)
        raid=self.raids.get(gid,0)>now and config["raid"] and "raid" not in skips
        if (config["hours"] or raid) and sent:
            arrival = self.db.execute("SELECT joined FROM arrivals WHERE gid=? AND mid=?", (gid, mid)).fetchone()
            links = bool(hosts or kind in ("link", "chat") or item["meta"].get("hasLink"))
            if raid and arrival and now-600<=arrival[0]<=sent and (links or kind in ATTACHMENTS):
                hits.append(Match("raid","Join surge · Link or attachment from a recent arrival.",config["raid_action"]))
            if arrival and arrival[0] <= sent < arrival[0] + config["hours"] * 3600:
                if (links and config["new_links"]) or (kind in ATTACHMENTS and config["new_files"]):
                    hits.append(Match("new", f"Restricted during the first {config['hours']} h.", config["new_action"]))

        if kind in ATTACHMENTS:
            action = config["images" if kind == "image" else "files"]
            if action != "off":
                hits.append(Match("media", f"{kind.capitalize()} attachment", action,
                                  "Images" if kind == "image" else "Other attachments"))
            if name.rpartition(".")[2] in config["extensions"] and "." in name:
                hits.append(Match("media", "Restricted file type", config["file_action"], "File type"))
            if config["max_mb"] and file.get("fileSize", 0) > config["max_mb"] * 1048576:
                hits.append(Match("media", f"Larger than {config['max_mb']} MB", config["file_action"], "File size"))

        limit, seconds = config["limit"], config["seconds"]
        if config["rate_action"] != "off" and "rate" not in skips and limit and max(armed, now - seconds) <= sent <= now + 2:
            window = self.rates[gid, mid]
            while window and window[0][0] <= now - seconds:
                window.popleft()
            iid = item["meta"]["itemId"]
            if not any(i == iid for _, i in window):
                window.append((sent, iid))
                if len(window) > limit:
                    window.popleft()
                    hits.append(Match("rate", f"Over {limit} messages in {seconds} seconds.", config["rate_action"]))
        return [h for h in hits if h.action != "off" and RULE_KEYS.get(h.kind, h.kind) not in skips], trusted
