# SPDX-License-Identifier: AGPL-3.0-only
"""Group-specific member actions. Only Rook-owned blocks can be lifted."""
import time
import json

from moderation import ORDINARY, ReviewError, fingerprint, group_name, label


DURATIONS = {300: "5 minutes", 3600: "1 hour", 86400: "1 day", 604800: "7 days", 0: "Permanent"}
ACTIONS = {"warn", "strike", "undo", "unwarn", "resetSteps", "ban", "lift"}


def identity(member):
    return fingerprint(str(member["memberId"]))


def mention(member):
    name = label(member)
    return "@'" + name + "'" if " " in name else "@" + name


class Members:
    def __init__(self, mod, demo=False):
        self.mod = mod
        mod.members = self
        self.db = mod.inbox.db
        self.demo = demo
        self.demo_rosters = {}
        self.retry = {}
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS moderation_members (
                gid INTEGER, mid INTEGER, identity TEXT, name TEXT, room TEXT, strikes INTEGER,
                warnings INTEGER, until REAL, revision INTEGER, PRIMARY KEY (gid,mid)
            );
            CREATE TABLE IF NOT EXISTS member_options (
                gid INTEGER, mid INTEGER, identity TEXT, note TEXT, skips TEXT, revision INTEGER,
                PRIMARY KEY(gid,mid,identity)
            );
            CREATE TABLE IF NOT EXISTS discipline (
                id INTEGER PRIMARY KEY, gid INTEGER, mid INTEGER, kind TEXT, stamp REAL
            );
            CREATE INDEX IF NOT EXISTS discipline_member ON discipline(gid,mid,kind);
            CREATE TABLE IF NOT EXISTS member_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT, gid INTEGER, mid INTEGER, name TEXT, room TEXT,
                action TEXT, detail TEXT, stamp REAL
            );
        """)
        # Existing counts predate timestamps. Start their expiry clock at migration.
        if "tracked" not in {r["name"] for r in self.db.execute("PRAGMA table_info(moderation_members)")}:
            self.db.execute("BEGIN")
            try:
                for r in self.db.execute("SELECT * FROM moderation_members"):
                    for kind,col in (("warn","warnings"),("strike","strikes")):
                        self.db.executemany("INSERT INTO discipline(gid,mid,kind,stamp) VALUES(?,?,?,?)",
                            ((r["gid"],r["mid"],kind,time.time()) for _ in range(r[col])))
                self.db.execute("ALTER TABLE moderation_members ADD COLUMN tracked INTEGER DEFAULT 1")
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    def find(self, gid, mid):
        return self.db.execute("SELECT * FROM moderation_members WHERE gid=? AND mid=?", (gid, mid)).fetchone()

    def history(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM member_history ORDER BY id DESC LIMIT 300")]

    def stats(self):
        return [dict(r) for r in self.db.execute(
            """SELECT gid,mid,name,room,strikes,warnings,until,revision,
            (SELECT count(*) FROM discipline d WHERE d.gid=m.gid AND d.mid=m.mid AND kind='step') AS steps
            FROM moderation_members m""")]

    def options(self,gid,mid,key):
        row=self.db.execute("SELECT * FROM member_options WHERE gid=? AND mid=? AND identity=?",
                            (gid,mid,key)).fetchone()
        return dict(note=row["note"],skips=json.loads(row["skips"]),revision=row["revision"]) if row else dict(note="",skips=[],revision=0)

    def exemptions(self,gid,member):
        if not member.get("memberId"):
            return set()
        return set(self.options(gid,member["groupMemberId"],identity(member))["skips"])

    async def file(self,gid,data):
        mid,key=data.get("mid"),data.get("identity")
        if type(mid) is not int or not any(m["mid"]==mid and m["identity"]==key for m in await self.roster(gid)):
            raise ReviewError("Member unavailable. Refresh the member list.")
        current=self.options(gid,mid,key)
        if data["op"]=="memberFile":
            history=[dict(r) for r in self.db.execute("""
                SELECT stamp,action,detail FROM member_history WHERE gid=? AND mid=?
                UNION ALL SELECT changed,status,reason FROM cases WHERE gid=? AND mid=?
                ORDER BY stamp DESC LIMIT 200""",(gid,mid,gid,mid))]
            return dict(current,history=history)
        if data.get("revision")!=current["revision"]:
            raise ReviewError("Member settings changed. Reopen this member.")
        note=data.get("note",current["note"])
        skips=data.get("skips",current["skips"])
        if not isinstance(note,str) or len(note)>2000:
            raise ReviewError("Keep notes under 2,000 characters.")
        if (not isinstance(skips,list) or len(skips)>9 or
                any(k not in ("words","sites","rate","new","media","flood","similar","raid","lure") for k in skips)):
            raise ReviewError("Check the selected rules.")
        if skips!=current["skips"]:
            if (gid in self.mod.live)!=(data.get("confirm") is True):
                raise ReviewError("Mode changed. Reopen member settings.")
            if gid in self.mod.live:
                await self.mod.checked_group(gid,"live")
            self.mod.reset_window(gid,mid)
        self.db.execute("INSERT OR REPLACE INTO member_options VALUES(?,?,?,?,?,?)",
                        (gid,mid,key,note.strip(),json.dumps(skips),current["revision"]+1))

    async def roster(self, gid):
        if self.demo:
            if gid not in self.demo_rosters:
                self.demo_rosters[gid] = [
                    dict(id=r["mid"],name=r["author"],role="member",key=fingerprint(str(r["mid"])),
                         status="connected",blocked=False,hidden=False)
                    for r in self.db.execute("SELECT DISTINCT mid,author FROM cases WHERE gid=?", (gid,))]
                for mid,name,status in [(301,"Rowan","pending_review"),(302,"Sam","connected"),(303,"Kim","left")]:
                    self.demo_rosters[gid].append(dict(id=mid,name=name,key=fingerprint(str(mid)),role="member",
                        status=status,blocked=False,hidden=False,bio="Community member",
                        support={"unread":1} if mid in (301,302) else None))
            members = [dict(groupMemberId=m["id"],localDisplayName=m["name"],groupId=gid,
                            memberId=str(m["id"]),memberRole=m["role"],memberStatus=m["status"],
                            blockedByAdmin=m["blocked"]) for m in self.demo_rosters[gid]]
        else:
            members = await self.mod.api.api_list_members(gid)
        result = []
        for member in members:
            if (member.get("memberRole") not in ORDINARY or member["groupId"] != gid
                    or member.get("memberStatus") in {"invited","removed","deleted","left","rejected","pending_approval","pending_review"}
                    or not member.get("memberId")):
                continue
            mid = member["groupMemberId"]
            row = self.find(gid, mid)
            if row and row["identity"] != identity(member):
                continue
            result.append({"mid": mid, "name": label(member), "identity": identity(member),
                           "trusted": bool(self.exemptions(gid,member)),
                           "mention": mention(member), "external": bool(member.get("blockedByAdmin") and
                           (not row or row["until"] is None))})
        return result

    def log(self, gid, mid, name, room, action, detail=""):
        self.db.execute("INSERT INTO member_history(gid,mid,name,room,action,detail,stamp) VALUES(?,?,?,?,?,?,?)",
                        (gid, mid, name, room, action, detail, time.time()))

    def external_change(self, gid, member):
        self.clear_block(gid,member["groupMemberId"],identity(member))

    def clear_block(self, gid, mid, key):
        row = self.find(gid, mid)
        if row and row["until"] is not None and row["identity"] == key:
            self.db.execute("UPDATE moderation_members SET until=NULL,revision=revision+1 WHERE gid=? AND mid=?",
                            (gid, mid))
            self.log(gid, mid, row["name"], row["room"], "external", "Block changed in SimpleX.")

    def mark(self,gid,mid,kind):
        self.db.execute("INSERT INTO discipline(gid,mid,kind,stamp) VALUES(?,?,?,?)",(gid,mid,kind,time.time()))

    def age(self,now):
        for gid,(config,_) in self.mod.rules.saved.items():
            days=config.get("expire_days",0)
            if not days:
                continue
            cutoff=now-days*86400
            stale=self.db.execute("""SELECT mid, SUM(kind='warn') AS w, SUM(kind='strike') AS s
                FROM discipline WHERE gid=? AND stamp<=? GROUP BY mid""",(gid,cutoff)).fetchall()
            if not stale:
                continue
            self.db.execute("BEGIN")
            try:
                for r in stale:
                    self.db.execute("""UPDATE moderation_members SET warnings=max(0,warnings-?),
                        strikes=max(0,strikes-?),revision=revision+1 WHERE gid=? AND mid=?""",
                        (r["w"],r["s"],gid,r["mid"]))
                self.db.execute("DELETE FROM discipline WHERE gid=? AND stamp<=?",(gid,cutoff))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise

    async def escalate(self,gid,author):
        mid=author["groupMemberId"]
        config,_=self.mod.rules.get(gid)
        row=self.find(gid,mid)
        if gid not in self.mod.live or not config["escalate"] or (row and row["until"] is not None):
            return
        count,last=self.db.execute("SELECT count(*),max(stamp) FROM discipline WHERE gid=? AND mid=? AND kind='step'",
                                   (gid,mid)).fetchone()
        if last and time.time()-last<30:
            return  # One burst can advance at most one step.
        name,room=label(author),self.mod.groups[gid]["name"]
        try:
            key=identity(author)
            if row and row["identity"]!=key or author.get("blockedByAdmin") is not False:
                raise ReviewError("Check member status.")
            if count>=2 and config["kick"]:
                fresh,_=await self.mod.checked_author(gid,mid,"kick")
                if identity(fresh)!=key or fresh.get("blockedByAdmin") is not False:
                    raise ReviewError("Membership changed.")
                removed=await self.mod.api.api_remove_members(gid,[mid],False)
                if not any(m["groupId"]==gid and m["groupMemberId"]==mid for m in removed):
                    raise ReviewError("Check member removal.")
                self.log(gid,mid,name,room,"kick","Automatic escalation")
            else:
                await self.act(gid,dict(action="warn" if count==0 else "ban",mid=mid,identity=key,
                    mention=mention(author),confirm=True,revision=row["revision"] if row else 0,
                    reason="Please follow the group rules. Further violations may restrict posting.",
                    duration=config["ban_for"]))
            self.mark(gid,mid,"step")
        except Exception:
            self.log(gid,mid,name,room,"failed","Escalation unconfirmed. Check the member in SimpleX.")
            await self.mod.alert()

    async def act(self, gid, data, expired=False):
        mid, action = data.get("mid"), data.get("action")
        if type(mid) is not int or action not in ACTIONS or data.get("confirm") is not True:
            raise ReviewError("Confirm a member action.")
        if not self.demo and (gid not in self.mod.live or self.mod.api is None):
            raise ReviewError("Preview only. Member actions are off.")
        row = self.find(gid, mid)
        revision = row["revision"] if row else 0
        if data.get("revision") != revision:
            raise ReviewError("Member status changed. Open it again.")
        if self.demo:
            member = next((m for m in await self.roster(gid) if m["mid"] == mid), None)
            if not member:
                raise ReviewError("Member not found.")
            key, name = member["identity"], member["name"]
            room = self.db.execute("SELECT room FROM cases WHERE gid=?", (gid,)).fetchone()[0]
        else:
            member, chat = await self.mod.checked_author(gid, mid, action)
            key, name = identity(member), label(member)
            room = group_name(chat["chatInfo"]["groupInfo"])
        if key != data.get("identity") or (row and key != row["identity"]):
            raise ReviewError("Membership changed. Refresh the group.")
        strikes, warnings, until = (row["strikes"], row["warnings"], row["until"]) if row else (0, 0, None)
        detail = ""
        def save():
            self.db.execute("""INSERT OR REPLACE INTO moderation_members
                            (gid,mid,identity,name,room,strikes,warnings,until,revision) VALUES(?,?,?,?,?,?,?,?,?)""",
                            (gid, mid, key, name, room, strikes, warnings, until, revision+1))
            self.log(gid, mid, name, room, "expired" if expired else action, detail)

        if action == "warn":
            reason = data.get("reason")
            if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 240:
                raise ReviewError("Enter a warning up to 240 characters.")
            target = member["mention"] if self.demo else mention(member)
            if target != data.get("mention"):
                raise ReviewError("The member name changed. Check the warning again.")
            text = f"{target} {reason.strip()}"
            if not self.demo:
                sent = await self.mod.api.api_send_messages(["group", gid], [
                    {"msgContent": {"type": "text", "text": text}, "mentions": {name: mid}}
                ])
                if not sent or sent[0]["chatInfo"]["groupInfo"]["groupId"] != gid:
                    raise ReviewError("Warning unconfirmed. Check SimpleX.")
            warnings += 1
            detail = reason.strip()
        elif action=="resetSteps":
            self.db.execute("DELETE FROM discipline WHERE gid=? AND mid=? AND kind='step'",(gid,mid))
        elif action=="unwarn":
            if not warnings:
                raise ReviewError("No active warnings.")
            warnings-=1
        elif action in ("strike", "undo"):
            if action == "undo" and strikes == 0:
                raise ReviewError("No strikes to undo.")
            strikes += 1 if action == "strike" else -1
            detail = f"{strikes} active"
        else:
            blocking = action == "ban"
            if not self.demo and type(member.get("blockedByAdmin")) is not bool:
                raise ReviewError("Block status unavailable. Check SimpleX.")
            if blocking:
                duration = data.get("duration")
                if type(duration) is not int or duration not in DURATIONS:
                    raise ReviewError("Choose how long to block posts.")
                if until is not None or member.get("blockedByAdmin") or member.get("external"):
                    raise ReviewError("Already blocked. Check SimpleX.")
                until = time.time() + duration if duration else 0
                detail = DURATIONS[duration]
            elif until is None:
                raise ReviewError("Rook has no active ban for this member.")
            else:
                until = None
            if not self.demo and (blocking or member.get("blockedByAdmin") is True):
                await self.mod.api.api_block_members_for_all(gid, [mid], blocking)
                # The SDK acknowledged the block. Persist its expiry before a second network call.
                if blocking:
                    save()
                try:
                    updated = await self.mod.api.api_list_members(gid)
                except Exception as exc:
                    raise ReviewError("Request accepted. Couldn’t verify the block. Check SimpleX.") from exc
                if not any(m["groupId"] == gid and m["groupMemberId"] == mid and identity(m) == key
                           and m.get("blockedByAdmin") is blocking for m in updated):
                    raise ReviewError("Block status unconfirmed. Check SimpleX.")
                if blocking:
                    return
            if self.demo:
                next(m for m in self.demo_rosters[gid] if m["id"]==mid)["blocked"]=blocking
            self.retry.pop((gid, mid), None)
        if action in ("warn","strike"):
            self.mark(gid,mid,action)
        if action in ("undo","unwarn"):
            self.db.execute("""DELETE FROM discipline WHERE id=(
                SELECT max(id) FROM discipline WHERE gid=? AND mid=? AND kind=?)""",
                (gid,mid,"warn" if action=="unwarn" else "strike"))
        save()

    async def expire(self):
        now = time.time()
        self.age(now)
        rows = self.db.execute("SELECT * FROM moderation_members WHERE until>0 AND until<=?", (now,)).fetchall()
        for row in rows:
            gid, mid = row["gid"], row["mid"]
            if (not self.demo and gid not in self.mod.live) or self.retry.get((gid, mid), 0) > now:
                continue
            try:
                await self.act(gid, dict(row, action="lift", confirm=True), expired=True)
            except Exception:
                # Leave it visible as overdue. Never clear an unconfirmed block.
                self.retry[gid, mid] = now + 60
