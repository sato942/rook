# SPDX-License-Identifier: AGPL-3.0-only
"""Exercise policy and member actions against a fake SimpleX transport."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import Rook, simulate
from moderation import REQUIRED_ROLES, ReviewError, role_issue
from rules import validate
from test_rook import message


class RuleTests(unittest.IsolatedAsyncioTestCase):
    async def check(self, rules, text, action, **options):
        result = await simulate(rules, {"kind": "text", "text": text, **options})
        self.assertEqual(result["action"], action, result)

    async def test_phrases_are_literal_and_unicode(self):
        c = {"words": ["BAD", "win a prize", "شراء الآن", "x.y", "a+b"]}
        for text in ["Bad!", "win   a PRIZE", "شراء الآن", "x.y", "A+b", "b\u200bad"]:
            await self.check(c, text, "Review")
        for text in ["badge", "xy", "aab"]:
            await self.check(c, text, "Allow")

    async def test_domain_boundaries_and_precedence(self):
        c = {"allowed":["trusted.example"], "blocked":["ads.trusted.example","banned.example"],
             "sites_action":"remove", "words":["never"]}
        await self.check(c, "Giveaway https://trusted.example/login", "Allow", count=4)
        await self.check(c, "Never https://trusted.example", "Review")
        await self.check(c, "ads.trusted.example", "Remove in Live")
        await self.check(c, "Visit banned.example.", "Remove in Live")
        await self.check(c, "Never https://banned.example!", "Remove in Live")
        await self.check(dict(c,only=True), "pic.jpg", "Allow", kind="image")
        await self.check(c, "https://trusted.example/a https://x.banned.example:443", "Remove in Live")
        await self.check(c, "notbanned.example", "Allow")
        await self.check(c, "banned.example.other", "Allow")
        await self.check(dict(c,only=True), "https://trusted.example.other", "Remove in Live")
        await self.check(dict(c,only=True), "https://trusted.example@outside.example", "Remove in Live")
        with self.assertRaises(ReviewError):
            validate({"allowed":["trusted.example"], "blocked":["trusted.example"]})

    async def test_media(self):
        c={"extensions":[".exe"], "images":"review", "max_mb":5, "file_action":"remove"}
        await self.check(c, "pic.jpg", "Review", kind="image")
        await self.check(c, "a.EXE", "Remove in Live", kind="file")
        await self.check(c, "a.pdf", "Remove in Live", kind="file", mb=6)
        await self.check(c, "a.pdf", "Allow", kind="file", mb=5)

    async def test_limit_and_newcomers(self):
        c={"limit":3,"hours":12,"new_action":"remove"}
        await self.check(c, "x", "Allow", count=3)
        await self.check(c, "x", "Review", count=4)
        await self.check(c, "https://example.com", "Remove in Live", new=True)
        await self.check(c, "hello", "Allow", new=True)
        await self.check(c, "a.jpg", "Remove in Live", new=True,kind="image")
        await self.check(c, "a.jpg", "Allow", kind="image")


class Connected(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.rook = Rook(self.folder, demo=False)
        self.addAsyncCleanup(self.rook.close)
        self.mod = self.rook.mod
        self.api = self.mod.api = AsyncMock()
        self.rook.mode = "preview"
        self.group = message(1)["chatInfo"]["groupInfo"]
        self.member = dict(message(1)["chatItem"]["chatDir"]["groupMember"],
                           memberId="stable", blockedByAdmin=False, memberStatus="connected")
        self.api.api_list_members.return_value = [self.member]
        self.api.api_list_groups.return_value = [self.group]
        self.api.api_list_contacts.return_value = []
        self.chat = {"chatInfo": {"type":"group", "groupInfo":self.group},"chatItems":[]}
        self.api.api_get_chat.return_value = self.chat
        self.api.api_send_messages.return_value = [message(10)]

        async def block(gid, members, flag):
            self.assertEqual((gid,members), (12,[31]))
            self.member["blockedByAdmin"] = flag
        self.api.api_block_members_for_all.side_effect = block
        await self.rook.refresh()

    def arm(self):
        with patch("moderation.time.time", return_value=time.time()-1):
            self.mod.arm(12)

    async def act(self, action, **params):
        roster, = await self.rook.action({"op":"roster","id":12})
        row = self.rook.members.find(12,31)
        await self.rook.action({"op":"member","id":12,"action":action,"mid":31,
            "confirm": True,"revision":row["revision"] if row else 0,
            "identity":roster["identity"], "mention":roster["mention"],**params})

    async def test_preview_new_rules_and_member_protection(self):
        await self.rook.action({"op":"rules","id":12,"config":{"words":["stop"],"words_action":"remove"},"revision":0})
        await self.mod.ingest(message(1,"STOP"))
        await self.mod.ingest(message(2,"STOP",gid=21))
        await self.mod.ingest(message(3,"STOP",role="admin"))
        row, = self.mod.inbox.list()
        self.assertEqual((row["gid"], row["planned"]), (12,1))
        for action in ["warn","strike","ban","lift"]:
            with self.assertRaises(ReviewError):
                await self.act(action, duration=0, reason="test")
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.arm()
        with self.assertRaises(ReviewError):
            await self.act("ban", duration=0, identity="different")
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_block_expiry_with_restart_and_preview(self):
        self.arm()
        await self.act("ban",duration=300)
        self.assertTrue(self.member["blockedByAdmin"])
        other=Rook(self.folder, demo=False)
        try:
            other.mod.api=self.api
            with patch("members.time.time",return_value=time.time()+320):
                await other.members.expire()
                self.assertTrue(self.member["blockedByAdmin"])
                other.mod.arm(12)
                await other.members.expire()
                self.assertFalse(self.member["blockedByAdmin"])
                self.assertIsNone(other.members.find(12,31)["until"])
        finally:
            await other.close()

    async def test_strike_warning_and_permanent_ban(self):
        self.arm()
        await self.act("warn", reason="Please stop.")
        room, sent = self.api.api_send_messages.await_args.args
        self.assertEqual(room,["group",12])
        self.assertEqual(sent[0]["mentions"],{"Member 31":31})
        await self.act("strike")
        self.assertEqual(self.rook.members.find(12,31)["strikes"],1)
        await self.act("undo")
        await self.act("ban",duration=0)
        await self.rook.members.expire()
        self.assertTrue(self.member["blockedByAdmin"])
        await self.act("lift")
        self.assertFalse(self.member["blockedByAdmin"])
        self.assertEqual(self.rook.members.find(12,31)["strikes"],0)
        self.assertEqual(self.rook.members.find(12,31)["warnings"],1)

    async def test_ban_expiry_survives_readback_error(self):
        self.arm()
        self.api.api_list_members.side_effect = [[self.member], [self.member], TimeoutError()]
        with self.assertRaisesRegex(ReviewError, "Request accepted"):
            await self.act("ban",duration=300)
        self.assertTrue(self.member["blockedByAdmin"])
        self.api.api_list_members.side_effect = None
        with patch("members.time.time",return_value=time.time()+320):
            await self.rook.members.expire()
        self.assertFalse(self.member["blockedByAdmin"])

    async def test_changed_rules_require_fresh_live_confirmation(self):
        self.mod.rules.save(12, {"images":"remove"}, 0)
        req = {"op":"enable","id":12,"revision":0,"confirm":True}
        with self.assertRaises(ReviewError):
            await self.rook.action(req)
        self.assertFalse(self.mod.live)
        await self.rook.action(dict(req, revision=1))
        self.assertIn(12,self.mod.live)

    async def test_live_roles_and_preview_only_rules(self):
        for role in ("member", "observer", "author", "unknown"):
            self.group["membership"]["memberRole"] = role
            await self.rook.refresh()
            self.assertFalse(self.rook.groups[12]["eligible"])
            with self.assertRaisesRegex(ReviewError, "Moderator"):
                await self.rook.action({"op":"enable","id":12,"confirm":True,"revision":0})
            self.assertNotIn(12,self.mod.live)
        self.group["membership"]["memberRole"] = "member"
        await self.rook.refresh()
        await self.rook.action({"op":"rules","id":12,"revision":0,"config":{"images":"remove"}})
        result = await self.rook.action({"op":"simulate","id":12,"kind":"image","text":"pic.jpg"})
        self.assertEqual(result["action"], "Remove in Live")
        self.assertNotIn(12,self.mod.live)
        for role in ("moderator", "admin", "owner"):
            self.group["membership"]["memberRole"] = role
            await self.rook.action({"op":"enable","id":12,"confirm":True,"revision":1})
            self.assertIn(12,self.mod.live)
            await self.act("strike")
            self.mod.disarm(12)
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_role_event_pauses_only_affected_group_and_never_rearms(self):
        another = message(1,gid=19)["chatInfo"]["groupInfo"]
        self.api.api_list_groups.return_value = [self.group,another]
        self.arm()
        self.mod.arm(19)
        self.group["membership"]["memberRole"] = "member"
        change = message(20)
        change["chatItem"]["content"] = {"rcvGroupEvent":{"type":"userRole","role":"member"}}
        await self.rook.event({"type":"newChatItems","chatItems":[change]})
        self.assertEqual(set(self.mod.live),{19})
        self.assertEqual(self.rook.groups[12]["role"],"member")
        self.group["membership"]["memberRole"] = "admin"
        await self.rook.event({"type":"memberRole","groupInfo":self.group})
        self.assertTrue(self.rook.groups[12]["eligible"])
        self.assertEqual(set(self.mod.live),{19})

    async def test_group_rechecked_before_rule_save_and_member_action(self):
        self.arm()
        self.group["membership"]["memberRole"] = "member"
        with self.assertRaisesRegex(ReviewError, "Moderator"):
            await self.rook.action({"op":"rules","id":12,"confirm":True,"revision":0,"config":{"images":"remove"}})
        self.assertFalse(self.mod.live)
        self.assertEqual(self.mod.rules.get(12)[1],0)
        self.assertFalse(self.rook.groups[12]["eligible"])
        self.arm()
        with self.assertRaisesRegex(ReviewError, "Moderator"):
            await self.act("warn", reason="Hello")
        self.api.api_send_messages.assert_not_awaited()
        self.assertFalse(self.mod.live)

    async def test_feature_specific_gate(self):
        # Exercise an Admin minimum without adding an Admin operation to Rook.
        self.arm()
        self.assertTrue(role_issue("admin","unknown"))
        with patch.dict(REQUIRED_ROLES, {"ban":"admin"}):
            with self.assertRaisesRegex(ReviewError, "Admin"):
                await self.act("ban",duration=300)
            self.api.api_block_members_for_all.assert_not_awaited()
            self.assertIn(12,self.mod.live)
            self.group["membership"]["memberRole"] = "admin"
            await self.act("ban",duration=300)
            self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)

    async def test_external_block_is_not_reversed(self):
        self.arm()
        await self.act("ban",duration=300)
        await self.rook.event({"type":"memberBlockedForAll","groupInfo":self.group,"member":self.member})
        with patch("members.time.time",return_value=time.time()+400):
            await self.rook.members.expire()
        self.api.api_block_members_for_all.assert_awaited_once_with(12,[31],True)
        with self.assertRaises(ReviewError):
            await self.act("lift")

    async def test_true_join_and_rate_windows(self):
        self.mod.rules.save(12, {"hours":1,"limit":2,"seconds":10},0)
        await self.mod.ingest(message(1,"https://known.example"))
        self.assertFalse(self.mod.inbox.list())
        await self.rook.event({"type":"memberAcceptedByOther","groupInfo":self.group,"member":self.member})
        self.mod.inbox.db.execute("UPDATE arrivals SET joined=joined-1")
        await self.mod.ingest(message(2,"https://new.example"))
        await self.mod.ingest(message(2,"https://new.example"))
        await self.mod.ingest(message(3,"rare"))
        await self.mod.ingest(message(4,"x",mid=32))
        self.assertEqual(sorted(r["kind"] for r in self.mod.inbox.list()),["new","rate"])
        self.mod.inbox.db.execute("UPDATE arrivals SET joined=joined-4000")
        await self.mod.ingest(message(5,"https://old.example"),now=time.time()+15)
        self.assertEqual(len(self.mod.inbox.list()),2)

    async def test_attachment_removal_rechecks_source(self):
        self.mod.rules.save(12,{"images":"remove"},0)
        self.arm()
        post=message(1,"")
        item=post["chatItem"]
        item["content"]["msgContent"]={"type":"image","text":"","image":"small preview"}
        item["file"]={"fileName":"picture.jpg","fileSize":3000,"fileId":4}
        self.chat["chatItems"]=[item]
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":post}]
        await self.mod.ingest(post)
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[1])
        self.assertEqual(self.mod.inbox.list()[0]["status"],"automatic")
        self.api.api_receive_file.assert_not_awaited()
        self.assertNotIn("small preview",str(self.mod.inbox.list()))

    async def test_reported_attachment_without_caption(self):
        self.arm()
        post = message(6,"")
        item = post["chatItem"]
        item["content"]["msgContent"]={"type":"image","text":"","image":"preview"}
        item["file"]={"fileName":"sample.png","fileSize":3000,"fileId":3}
        self.chat["chatItems"]=[item]
        report = message(9,mid=43)
        report["chatItem"]["content"]["msgContent"]={"type":"report","reason":"content"}
        quote = report["chatItem"]["quotedItem"] = {"itemId":6, "chatDir":item["chatDir"],
                                                    "content":{"type":"image","text":""}}
        await self.mod.ingest(report)
        case, = self.mod.inbox.list()
        self.assertEqual((case["mid"],case["media"],case["planned"]), (31,"image",0))
        self.assertIn("sample.png",case["body"])
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_delete_member_chat_item.return_value=[{"deletedChatItem":post}]
        await self.mod.remove(case["id"])
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12,[6])
        quote["itemId"]=7
        await self.mod.ingest(report)
        self.assertEqual(self.mod.inbox.list()[0]["copies"],0)

    async def test_candidate_rule_changes_and_replay(self):
        self.arm()
        req={"op":"rules","id":12,"config":{"limit":1,"rate_action":"remove"},"revision":0}
        with self.assertRaises(ReviewError):
            await self.rook.action(req)
        await self.rook.action(dict(req,confirm=True))
        with self.assertRaises(ReviewError):
            await self.rook.action(dict(req,confirm=True))
        await self.mod.ingest(message(1,"x",age=45))
        await self.mod.ingest(message(2,"y",age=45))
        self.api.api_delete_member_chat_item.assert_not_awaited()
