# SPDX-License-Identifier: AGPL-3.0-only
"""Group moderation rules and a local, short-lived review inbox."""

from collections import defaultdict, deque
from datetime import datetime
import hashlib
import json
import re
import sqlite3
import time

from rules import ATTACHMENTS, POSTS, Rules, ReviewError, description, signature

WINDOW = 30
COPIES = 4
# These are Rook's minimum roles. Even a local strike requires an armed group.
ROLE_LEVEL = {"moderator": 1, "admin": 2, "owner": 3}
REQUIRED_ROLES = {
    "live": "moderator", "reports": "moderator", "remove": "moderator",
    "warn": "moderator", "strike": "moderator", "undo": "moderator",
    "unwarn": "moderator", "resetSteps": "moderator",
    "ban": "moderator", "lift": "moderator",
    "approve": "moderator", "hide": "moderator", "block": "moderator",
    "local": "moderator", "alias": "moderator", "retention": "moderator",
    "tags": "moderator", "appearance": "moderator", "clear": "moderator", "leave": "moderator",
    "invite": "admin", "link": "admin", "shortLink": "admin", "revoke": "admin", "role": "admin", "kick": "admin",
    "profile": "owner", "permissions": "owner", "admission": "owner", "advanced": "owner",
    "delete": "owner",
}
ORDINARY = {"member", "author", "observer"}
ACTIVE = {"connected", "complete", "creator", "announced"}
URL = re.compile(r"https?://[\w.-]+\.\w+", re.I)
LURE = re.compile(
    r"\b(?:claim (?:your |a )?(?:reward|prize|bonus)|free (?:crypto|tokens|gift)|"
    r"guaranteed (?:profit|returns)|verify your (?:account|wallet)|double your money|"
    r"limited.time offer|giveaway)\b", re.I
)


def fingerprint(text):
    return hashlib.sha256(text.encode()).hexdigest()


def label(member):
    return member.get("localDisplayName") or member.get("memberProfile", {}).get("displayName") or "Unknown member"


def group_name(group):
    return group.get("localDisplayName") or group["groupProfile"]["displayName"]


def role_issue(role, feature):
    required = REQUIRED_ROLES.get(feature)
    if required not in ROLE_LEVEL:
        return "This action is unavailable."
    if ROLE_LEVEL.get(role, 0) < ROLE_LEVEL[required]:
        current = (role or "unknown").capitalize()
        return f"Rook’s role is {current}. Assign {required.capitalize()} in SimpleX, then refresh."
    return ""


def full_delete(group):
    pref = group.get("fullGroupPreferences", {}).get("fullDelete", {})
    rank = ROLE_LEVEL.get(group["membership"].get("memberRole"), 0)
    return pref.get("enable") == "on" and rank >= ROLE_LEVEL.get(pref.get("role"), 0)


def group_details(group):
    own = group["membership"]
    role, status = own.get("memberRole"), own.get("memberStatus")
    return {"name": group_name(group), "role": role, "status": status,
            "fullDelete": full_delete(group), "eligible": status in ACTIVE and not role_issue(role, "live")}


def received(item):
    if item.get("chatDir", {}).get("type") != "groupRcv":
        return None
    if item.get("content", {}).get("type") != "rcvMsgContent" or item["meta"].get("itemDeleted"):
        return None
    return item["content"]["msgContent"]


def timestamp(meta):
    try:
        return datetime.fromisoformat(meta["itemTs"]).timestamp()
    except (ValueError, TypeError, KeyError):
        return 0


class Inbox:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT, gid INTEGER, room TEXT, mid INTEGER,
                author TEXT, body TEXT, digest TEXT, targets TEXT, kind TEXT, reason TEXT,
                created REAL, changed REAL, status TEXT DEFAULT 'pending', error TEXT DEFAULT '',
                revision INTEGER NOT NULL DEFAULT 1
            )
        """)
        self.db.execute("CREATE INDEX IF NOT EXISTS group_cases ON cases(gid,mid)")
        columns = {row["name"] for row in self.db.execute("PRAGMA table_info(cases)")}
        if "planned" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN planned INTEGER DEFAULT 0")
        if "report_id" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN report_id INTEGER")
        if "media" not in columns:
            self.db.execute("ALTER TABLE cases ADD COLUMN media TEXT DEFAULT ''")
        self.prune()

    def prune(self):
        self.db.execute("DELETE FROM cases WHERE changed < ?", (time.time() - 7 * 86400,))

    def get(self, case_id):
        row = self.db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if row is None:
            raise ReviewError("This review is no longer available.")
        return row

    def matching(self, gid, ids):
        return self.db.execute("""
            SELECT * FROM cases WHERE gid=? AND EXISTS (
                SELECT 1 FROM json_each(cases.targets) WHERE value IN (SELECT value FROM json_each(?))
            )
        """, (gid, json.dumps(ids))).fetchall()

    def add(self, group, member, text, ids, kind, reason, now, error="", *, item=None, planned=False):
        preview = text if len(text) <= 1200 else text[:1199] + "…"
        cur = self.db.execute("""
            INSERT INTO cases (gid,room,mid,author,body,digest,targets,kind,reason,created,changed,error,planned,media)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (group["groupId"], group_name(group), member.get("groupMemberId"), label(member),
              preview, fingerprint(signature(item) if item else text), json.dumps(ids), kind, reason,
              now, now, error, int(planned), item["content"]["msgContent"]["type"] if item else ""))
        return cur.lastrowid

    def update(self, case_id, status, error=""):
        self.db.execute("UPDATE cases SET status=?,changed=?,error=?,revision=revision+1 WHERE id=?",
                        (status, time.time(), error, case_id))

    def reconcile(self, gid, deleted, archived=()):
        """Only close a case when its last original or its own report is gone."""
        deleted, archived = set(deleted), set(archived)
        for row in self.db.execute("SELECT id,targets,report_id FROM cases WHERE gid=? AND status='pending'",(gid,)).fetchall():
            targets = json.loads(row["targets"])
            left = [i for i in targets if i not in deleted]
            if len(left) < len(targets):
                if left:
                    self.db.execute("UPDATE cases SET targets=?,revision=revision+1,changed=? WHERE id=?",
                                    (json.dumps(left),time.time(),row["id"]))
                else:
                    self.update(row["id"],"removed")
            elif row["report_id"] and row["report_id"] in archived:
                self.update(row["id"],"kept")

    def list(self):
        rows = self.db.execute("""
            SELECT id,gid,mid,room,author,body,kind,reason,created,changed,status,error,revision,planned,media,report_id,
                   json_array_length(targets) AS copies,mid IS NOT NULL AS identified
            FROM cases ORDER BY changed DESC
        """)
        return [dict(row) for row in rows]


class Moderator:
    def __init__(self, inbox):
        self.inbox = inbox
        self.rules = Rules(inbox.db)
        self.groups = {}
        self.live = {}  # group ID -> arm time. Never persisted.
        self.recent = defaultdict(lambda: deque(maxlen=COPIES))
        self.members = None
        self.api = None
        self.recipient = None
        self.next_alert = 0
        self.alert_error = ""

    def disarm(self, gid):
        self.live.pop(gid, None)
        self.reset_window(gid)

    def reset_window(self, gid, mid=None):
        self.rules.reset(gid,mid)
        for key in list(self.recent):
            if key[0] == gid and (mid is None or key[1]==mid):
                del self.recent[key]

    def arm(self, gid):
        self.disarm(gid)
        self.live[gid] = time.time()

    def prune(self):
        self.inbox.prune()
        self.rules.prune(time.time())
        cutoff = time.time() - WINDOW
        for key, posts in list(self.recent.items()):
            if posts[-1][0] < cutoff:
                del self.recent[key]

    async def joined(self,group,mid,when,now=None):
        gid=group["groupId"]
        if group.get("useRelays") or group.get("businessChat") or not self.rules.joined(gid,mid,when,now):
            return
        if self.members:
            self.members.log(gid,0,"Rook",group_name(group),"raid","Join surge · Extra checks for 10 minutes.")
        await self.alert("Rook detected a surge of new members. Check the group in Rook.")

    async def ingest(self, entry, now=None):
        """Only incoming, main-thread group messages can reach the rules."""
        now = time.time() if now is None else now
        info, item = entry["chatInfo"], entry["chatItem"]
        if info["type"] != "group" or info.get("groupChatScope"):
            return
        group = info["groupInfo"]
        gid = group["groupId"]
        if group.get("useRelays") or group.get("businessChat"):
            return
        event = item.get("content", {}).get("rcvGroupEvent") or {}
        if event.get("type") in ("memberAdded", "memberAccepted"):
            joined = timestamp(item["meta"])
            if 0 < joined <= now + 2:
                await self.joined(group,event["groupMemberId"],joined,now)
            return
        content = received(item)
        if not content:
            return
        if content["type"] == "report":
            await self.report(group, item, content, now)
            return
        if content["type"] not in POSTS:
            return
        text = content.get("text", "").strip()
        meta = item["meta"]
        if meta.get("itemLive") or meta.get("itemEdited") or meta.get("forwardedByMember"):
            return
        member = item["chatDir"]["groupMember"]
        if member.get("memberRole") not in ORDINARY or member.get("groupId") != gid:
            return
        iid = meta["itemId"]
        sent = timestamp(meta)
        mid = member["groupMemberId"]
        skips = self.members.exemptions(gid,member) if self.members else set()
        hits, trusted = self.rules.check(gid, mid, item, sent, now, self.live.get(gid, 0), skips)
        if hits:
            if self.inbox.matching(gid, [iid]):
                return
            hit = next((h for h in hits if h.action == "remove"), hits[0])
            planned = hit.action == "remove"
            reason = "\n".join(dict.fromkeys(h.reason for h in hits))
            case_id = self.inbox.add(group, member, description(item) or content["type"], [iid],
                                     hit.kind, reason, now, item=item, planned=planned)
            if planned and gid in self.live and self.live[gid] <= sent <= now + 2 and sent >= now - 30:
                try:
                    await self.remove(case_id, automatic=True)
                    return
                except ReviewError:
                    pass
            await self.alert()
            return
        if trusted or content["type"] not in ("text", "link") or item.get("quotedItem"):
            return
        similar = ("similar" not in skips and self.rules.similar(gid,mid,iid,text,sent,now,self.live.get(gid,0)))
        linked = bool(URL.search(text))
        if not linked and len(text) < 20:
            return
        key = (gid, mid, fingerprint(signature(item)))
        burst = False
        if now - WINDOW <= sent <= now + 2 and sent >= self.live.get(gid, 0):
            posts = self.recent[key]
            while posts and posts[0][0] < now - WINDOW:
                posts.popleft()
            if any(post[1] == iid for post in posts):
                return
            posts.append((sent, iid))
            burst = len(posts) == COPIES and max(t for t, _ in posts) - min(t for t, _ in posts) <= WINDOW
        if burst and "flood" not in skips:
            ids = [i for _, i in posts]
            kind = "flood" if linked else "repeat"
            reason = "Four identical posts from the same member within 30 seconds."
        elif similar:
            ids,kind=[iid],"similar"
            reason="Three very similar posts from one member within a minute. Check for spam."
        elif linked and "lure" not in skips and LURE.search(text):
            ids, kind = [iid], "link"
            reason = "A link appears alongside language often used in scams."
            # Avoid multiple alerts for the same promotion within one burst.
            if key in self.recent and len(self.recent[key]) > 1:
                return
        else:
            return
        existing = self.inbox.matching(gid, ids)
        if any(r["status"] == "kept" or r["kind"] == "report" for r in existing):
            return
        acted = {i for r in existing if r["status"] != "pending" for i in json.loads(r["targets"])}
        pending = [r for r in existing if r["status"] == "pending"]
        ids = [i for i in ids if i not in acted]
        if not ids:
            return
        planned = kind == "flood" and self.rules.get(gid)[0]["flood"] == "remove"
        if pending:
            case = pending[0]
            if not burst or case["error"]:
                return
            case_id = case["id"]
            combined = list(dict.fromkeys(json.loads(case["targets"]) + ids))
            self.inbox.db.execute("UPDATE cases SET targets=?,kind=?,reason=?,changed=?,planned=?,revision=revision+1 WHERE id=?",
                                  (json.dumps(combined), kind, reason, now, planned, case_id))
        else:
            case_id = self.inbox.add(group, member, text, ids, kind, reason, now, item=item, planned=planned)
        if planned and gid in self.live:
            try:
                await self.remove(case_id, automatic=True)
                return
            except ReviewError:
                pass
        if not pending:
            await self.alert()

    async def report(self, group, item, content, now):
        # The outer sender is the reporter. Only the quoted original can be moderated.
        quote = item.get("quotedItem") or {}
        direction = quote.get("chatDir") or {}
        member = direction.get("groupMember") or {}
        quoted = quote.get("content") or {}
        text = quoted.get("text", "").strip()
        target = (direction.get("type") == "groupRcv" and member.get("groupId") == group["groupId"]
                  and member.get("groupMemberId") and quote.get("itemId"))
        original = None
        valid = target and text and quoted.get("type") in ("text", "link")
        if target and quoted.get("type") in ATTACHMENTS and self.api:
            # Quotes can omit attachment metadata. Bind the decision to the original.
            try:
                chat = await self.api.api_get_chat("group", group["groupId"], 200)
                info = chat["chatInfo"]
                if (info["type"] == "group" and not info.get("groupChatScope")
                        and info["groupInfo"]["groupId"] == group["groupId"]):
                    for post in chat["chatItems"]:
                        if post["meta"]["itemId"] != target:
                            continue
                        body = received(post)
                        author = post["chatDir"].get("groupMember") or {}
                        if (body and body["type"] == quoted["type"] and not post["meta"].get("itemEdited")
                                and not post["meta"].get("itemLive") and author.get("groupId") == group["groupId"]
                                and author.get("groupMemberId") == member["groupMemberId"]):
                            text = description(post)
                            original, valid = post, True
                        break
            except Exception:
                # Keep the report even if the original has disappeared.
                valid = False
        ids = [quote["itemId"]] if valid else []
        reason = "Reported for " + {"spam": "spam", "content": "inappropriate content",
                                     "community": "a rule violation", "profile": "a profile issue"}.get(
                                         content.get("reason"), "another reason") + "."
        if content.get("text"):
            reason += " " + content["text"][:350]
        error = "" if valid else "Couldn’t verify this post. Check the original in SimpleX."
        matches = self.inbox.matching(group["groupId"], ids)
        if matches:
            for row in matches:
                if row["status"] == "pending" or (row["status"] == "kept" and row["kind"] != "report"):
                    self.inbox.db.execute("UPDATE cases SET kind='report',report_id=?,planned=0,reason=?,changed=?,status='pending',revision=revision+1 WHERE id=?",
                                          (item["meta"]["itemId"], reason, now, row["id"]))
                    await self.alert()
            return
        case_id=self.inbox.add(group, member, text or "Original unavailable", ids, "report", reason, now, error, item=original)
        self.inbox.db.execute("UPDATE cases SET report_id=? WHERE id=?", (item["meta"]["itemId"],case_id))
        await self.alert()

    async def alert(self,text="Rook has new messages for review. Open your local inbox."):
        if self.recipient is None or time.monotonic() < self.next_alert:
            return
        self.next_alert = time.monotonic() + 60
        try:
            await self.api.api_send_text_message(["direct", self.recipient],text)
            self.alert_error = ""
        except Exception:
            self.alert_error = "SimpleX alert could not be sent. Your inbox is up to date."

    async def checked_group(self, gid, feature, count=1):
        chat = await self.api.api_get_chat("group", gid, count)
        info = chat["chatInfo"]
        group = info.get("groupInfo") or {}
        if (info["type"] != "group" or info.get("groupChatScope") or group.get("groupId") != gid
                or group.get("useRelays") or group.get("businessChat")):
            self.disarm(gid)
            raise ReviewError("Group unavailable. Live moderation is off.")
        details = group_details(group)
        if gid in self.groups:
            self.groups[gid] = details
        if not details["eligible"]:
            self.disarm(gid)
            if feature or details["status"] not in ACTIVE:
                raise ReviewError(role_issue(details["role"], "live") or "Group inactive. Live moderation is off.")
        if feature is None:
            return chat
        issue = role_issue(details["role"], feature)
        if issue:
            raise ReviewError(issue)
        return chat

    async def checked_author(self, gid, mid, feature, count=1):
        chat = await self.checked_group(gid, feature, count)
        own = chat["chatInfo"]["groupInfo"]["membership"]
        members = await self.api.api_list_members(gid)
        author = next((m for m in members if m["groupMemberId"] == mid), None)
        if (not author or author["memberRole"] not in ORDINARY or author["groupId"] != gid
                or mid == own.get("groupMemberId") or author.get("memberStatus") in
                {"removed","left","deleted","invited","rejected","pending_approval","pending_review"}):
            raise ReviewError("This author is unavailable or protected. Check in SimpleX.")
        return author, chat

    async def remove(self, case_id, automatic=False, expected_delete=None):
        row = self.inbox.get(case_id)
        gid = row["gid"]
        ids = json.loads(row["targets"])
        if gid not in self.live or self.api is None:
            raise ReviewError("Live moderation is off for this group.")
        if row["status"] != "pending" or not ids or not row["mid"]:
            raise ReviewError("There is no verified pending message to remove.")
        try:
            # Re-read originals and current permissions. Never trust IDs from the browser.
            author, chat = await self.checked_author(gid, row["mid"], "remove", 200)
            if expected_delete is not None and expected_delete != full_delete(chat["chatInfo"]["groupInfo"]):
                raise ReviewError("Deletion settings changed. Check the updated confirmation.")
            originals = {i["meta"]["itemId"]: i for i in chat["chatItems"]}
            for iid in ids:
                item = originals.get(iid)
                body = received(item) if item else None
                if (not body or body["type"] not in POSTS
                        or item["chatDir"]["groupMember"]["groupMemberId"] != row["mid"]
                        or (row["media"] and body["type"] != row["media"])
                        or (not row["media"] and body["type"] not in ("text", "link"))
                        or fingerprint(signature(item) if row["media"] else body.get("text", "").strip()) != row["digest"]
                        or item["meta"].get("itemLive") or item["meta"].get("itemEdited")):
                    raise ReviewError("Original changed or unavailable in recent history. Check in SimpleX.")
                if automatic and (not row["planned"] or row["kind"] == "report"
                                  or timestamp(item["meta"]) < max(self.live[gid], time.time() - WINDOW)):
                    raise ReviewError("This message needs a manual check.")
            results = await self.api.api_delete_member_chat_item(gid, ids)
            confirmed = {result["deletedChatItem"]["chatItem"]["meta"]["itemId"] for result in results
                         if result["deletedChatItem"]["chatInfo"]["groupInfo"]["groupId"] == gid}
            if confirmed != set(ids):
                raise ReviewError("Removal was only partly confirmed. Check SimpleX before acting again.")
        except Exception as exc:
            message = str(exc) if isinstance(exc, ReviewError) else "Removal unconfirmed. Check the group in SimpleX."
            self.inbox.update(case_id, "pending", message)
            raise ReviewError(message) from exc
        self.inbox.update(case_id, "automatic" if automatic else "removed")
        if automatic and self.members and self.rules.get(gid)[0]["escalate"]:
            await self.members.escalate(gid,author)
