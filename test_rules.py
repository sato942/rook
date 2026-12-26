# SPDX-License-Identifier: AGPL-3.0-only
"""Exercise policy and member actions against a fake SimpleX transport."""
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app import Rook, simulate
from moderation import REQUIRED_ROLES, ReviewError, role_issue
from rules import Rules, validate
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

    async def test_disguise_modes_and_whole_words(self):
        c = dict(words=["Tavros", "free gift", "Ann", "Rook"], words_action="remove")
        for mode, expected in [("off", "Allow"), ("review", "Review"), ("enforce", "Remove in Live")]:
            rules = dict(c, word_disguises=mode)
            await self.check(rules, "TAVROS!", "Remove in Live")
            for sample in ("T.4.v.r.0.$", "T@vr0$", "T a v r o s", "T\u200bavros", "Ｔａｖｒｏｓ",
                           "T_a_v_r_o_s", "R00k", "fr33 g!ft", "fr33 gift"):
                with self.subTest(mode=mode, sample=sample):
                    await self.check(rules, "Try " + sample + " now", expected)
            await self.check(rules, "T.4.v.r.0.$.pdf", expected, kind="file")
            for sample in ("Tаvros", "Távros", "Tavvvros", "T🔥avros", "ᴛᴀᴠʀᴏꜱ", "T\u20e3avros"):
                await self.check(rules, sample, "Allow" if mode == "off" else "Review")
            for sample in ("Joanne", "Rok", "Brook", "visit Tavro Springs", "rookery", "Tavros123"):
                await self.check(rules, sample, "Allow")
        await self.check(dict(c, words_action="review", word_disguises="enforce"), "T@vr0$", "Review")

    async def test_ambiguous_matches_and_combined_disguises(self):
        rules = dict(words=["hello", "goat", "spam", "cat", "شراء الآن"],
                     word_disguises="enforce", words_action="remove")
        for sample in ("he11o", "go at", "c@t", "شـراء الآن", "ѕ.p.4.m"):
            await self.check(rules, sample, "Review")
        for sample in ("$p@m", "s.p.4.m", "s\u200bp@M"):
            await self.check(rules, sample, "Remove in Live")
        await self.check(rules, "spammer", "Allow")
        for key in ("word_disguises", "name_disguises"):
            with self.assertRaises(ReviewError):
                validate({key: "always"})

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

    async def test_post_action_matrix(self):
        link = "https://garden.example"
        examples = [
            ("sites_action", "sites", dict(blocked=["garden.example"]), link, {}),
            ("lure_action", "sites", {}, "Claim your prize " + link, {}),
            ("rate_action", "rate", dict(limit=2), "Hi", dict(count=3)),
            ("new_action", "new", dict(hours=2), link, dict(new=True)),
            ("images", "media", {}, "photo.jpg", dict(kind="image")),
            ("files", "media", {}, "document.pdf", dict(kind="file")),
            ("file_action", "media", dict(extensions=["exe"]), "app.exe", dict(kind="file")),
            ("file_action", "media", dict(max_mb=10), "app.zip", dict(kind="file", mb=11)),
            ("flood", "flood", {}, link, dict(count=4)),
            ("repeat_action", "flood", {}, "This is a long repeated message.", dict(count=4)),
            ("similar_action", "similar", {}, "Please look at my new garden plants", dict(count=3, variations=True)),
            ("raid_action", "raid", dict(raid=3), link, dict(surge=True)),
        ]
        for key, section, settings, sample, extra in examples:
            for action, result in (("off", "Allow"), ("review", "Review"), ("warn", "Warn in Live"),
                                   ("remove", "Remove in Live"), ("remove_warn", "Remove + Warn in Live"),
                                   ("remove_strike", "Remove + Strike in Live"),
                                   ("remove_block", "Remove + Block in Live · for 5 minutes")):
                with self.subTest(rule=key, action=action):
                    config = {**settings, key:action, section+"_block_for":300}
                    await self.check(config, sample, result, **extra)

    async def test_old_settings_and_invalid_actions(self):
        old = validate({"similar":True, "images":"allow", "files":"allow"})
        self.assertEqual((old["similar_action"], old["images"], old["files"]), ("review","off","off"))
        self.assertEqual(validate({"similar":False})["similar_action"], "off")
        for config in (dict(rate_block_for=-1), dict(media_block_for=0.1), dict(raid_action="kick"),
                       dict(extensions=["zip"], file_action="warn_ban"), dict(flood="enforce")):
            with self.assertRaises(ReviewError):
                validate(config)
        await self.check(dict(allowed=["garden.example"], lure_action="remove_warn"),
                         "Free gift https://garden.example", "Allow")
        await self.check(dict(only=True, allowed=["different.example"], sites_action="warn"),
                         "https://garden.example", "Warn in Live")

    async def test_all_post_rules_compete_across_previous_boundaries(self):
        config = dict(words=["gift"], words_action="review", blocked=["garden.example"],
                      sites_action="warn", limit=2, rate_action="remove", hours=1, new_action="review",
                      raid=2, raid_action="remove_warn", lure_action="remove_strike", flood="remove_block")
        sample = dict(kind="text", text="Free gift https://garden.example", count=4, new=True, surge=True)
        result = await simulate(config, sample)
        self.assertEqual(result["action"], "Remove + Block in Live · for 1 hour")
        self.assertEqual([m["rule"] for m in result["matches"]],
                         ["Repeated links", "Suspicious links", "Raid protection", "Message limit",
                          "Domain rule", "Blocked words", "New members"])
        await self.check(dict(config, flood="off"), sample["text"], "Remove + Strike in Live", count=4)
        await self.check(dict(words=["garden"], similar_action="remove_warn"),
                         "Visit my community garden this afternoon", "Remove + Warn in Live",
                         count=3, variations=True)

    async def test_exact_and_disguised_phrases_compete_without_reclassifying_literals(self):
        config = dict(words=["offer", "tavros"], words_action="remove", word_disguises="remove_strike")
        result = await simulate(config, dict(kind="text", text="Offer T@vr0$"))
        self.assertEqual(result["action"], "Remove + Strike in Live")
        self.assertEqual([m["rule"] for m in result["matches"]], ["Disguised spelling", "Blocked words"])
        await self.check(config, "Offer tavros", "Remove in Live")
        await self.check(config, "Offer Tаvros", "Remove in Live")  # Cyrillic а is uncertain.

    async def test_longest_block_wins_in_either_order_including_until_lifted(self):
        config = dict(words=["gift"], words_action="remove_block", lure_action="remove_block")
        for first, second, winner, duration in (
                (300, 86400, "Suspicious links", "for 1 day"),
                (604800, 3600, "Blocked words", "for 7 days"),
                (0, 604800, "Blocked words", "until lifted"),
                (86400, 0, "Suspicious links", "until lifted")):
            result = await simulate(dict(config, word_block_for=first, sites_block_for=second),
                                    dict(kind="text", text="Free gift https://garden.example"))
            self.assertEqual(result["action"], "Remove + Block in Live · " + duration)
            self.assertEqual(result["matches"][0]["rule"], winner)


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
        self.group["membership"].update(groupId=12, groupMemberId=1, memberId="self",
                                        memberProfile={"displayName": "Rook"})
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

    async def test_legacy_switch_and_group_policy_reload(self):
        db = self.mod.inbox.db
        db.execute("""INSERT INTO policies VALUES (12,'{"lookalikes":false}',3)""")
        rules = Rules(db)
        c, revision = rules.get(12)
        self.assertEqual((c["name_disguises"], c["word_disguises"], revision), ("off", "review", 3))
        self.assertNotIn("lookalikes", c)
        rules.save(12, dict(c, word_disguises="enforce"), revision)
        self.assertEqual(Rules(db).get(12)[0]["word_disguises"], "review")
        db.execute("""INSERT INTO policies VALUES (14,'{"name_action":"warn","name_disguises":"enforce",
                        "words_action":"remove","word_disguises":"enforce"}',5)""")
        migrated, version = Rules(db).get(14)
        self.assertEqual((migrated["name_disguises"], migrated["word_disguises"], version), ("warn", "remove", 5))
        self.assertEqual(Rules(db).get(13)[0]["name_disguises"], "review")

    async def test_disguised_caption_trust_and_filename_priority(self):
        rules = self.mod.rules
        rules.save(12, dict(words=["tavros"], words_action="remove"), 0)
        item = message(1, "T@vr0$")["chatItem"]
        item["content"]["msgContent"]["type"] = "image"
        item["file"] = dict(fileName="ordinary.jpg")
        hits, _ = rules.check(12, 31, item, 0, 0)
        self.assertEqual((hits[0].kind, hits[0].action), ("disguised", "review"))
        self.assertIn("tavros", hits[0].reason)
        self.assertFalse(rules.check(12, 31, item, 0, 0, skips={"words"})[0])
        self.assertFalse(rules.check(22, 31, item, 0, 0)[0])
        item["file"]["fileName"] = "Tavros.jpg"
        self.assertEqual(rules.check(12, 31, item, 0, 0)[0][0].action, "remove")

    async def matched_post(self, number, text, *, media=None, name="", age=0):
        entry = message(number, text, age=age)
        item = entry["chatItem"]
        item["chatDir"]["groupMember"] = self.member.copy()
        if media:
            item["content"]["msgContent"]["type"] = media
            item["file"] = dict(fileName=name, fileId=number, fileSize=100)
        self.chat["chatItems"].append(item)
        async def remove(gid, ids):
            originals = {i["meta"]["itemId"]:i for i in self.chat["chatItems"]}
            return [dict(deletedChatItem=dict(chatInfo=self.chat["chatInfo"], chatItem=originals[i])) for i in ids]
        self.api.api_delete_member_chat_item.side_effect = remove
        await self.mod.ingest(entry)

    async def test_repeated_text_strikes_once_per_burst(self):
        self.mod.rules.save(12, dict(repeat_action="remove_strike", escalate=True), 0)
        self.arm()
        for i in range(1, 11):
            await self.matched_post(i, "The same repeated text from this user.")
        batches = [c.args[1] for c in self.api.api_delete_member_chat_item.await_args_list]
        self.assertEqual(batches, [[1,2,3,4], [5], [6], [7], [8], [9], [10]])
        card, = self.rook.state()["cases"]
        self.assertEqual(card["burst"]["removed"], 10)
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 1)
        self.api.api_send_messages.assert_not_awaited()

    async def test_repeated_link_consolidates_prior_review(self):
        self.mod.rules.save(12, dict(flood="remove_warn", lure_action="review"), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "Free gift https://garden.example")
        case, = self.mod.inbox.list()
        self.assertEqual((case["kind"], case["status"], case["copies"]), ("flood", "automatic", 4))
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1, 2, 3, 4])
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("repeatedly", str(self.api.api_send_messages.await_args))

    async def test_repeat_wins_and_merges_reviews_without_double_strikes(self):
        self.mod.rules.save(12, dict(words=["garden"], words_action="review", limit=2,
                                     rate_action="review", flood="remove_strike", escalate=True), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "Visit the garden https://garden.example")
        case, = self.mod.inbox.list()
        self.assertEqual((case["status"], case["copies"]), ("automatic", 4))
        self.assertEqual([m["rule"] for m in case["matches"]], ["Repeated links", "Blocked words", "Message limit"])
        await self.mod.ingest(dict(chatInfo=self.chat["chatInfo"], chatItem=self.chat["chatItems"][-1]))
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1, 2, 3, 4])
        stats, = self.rook.members.stats()
        self.assertEqual((stats["strikes"], stats["warnings"], stats["steps"]), (1, 0, 0))
        self.api.api_send_messages.assert_not_awaited()

    async def test_stronger_single_post_rule_never_punishes_earlier_copies(self):
        self.mod.rules.save(12, dict(limit=3, rate_action="remove_strike", flood="remove_warn"), 0)
        self.arm()
        for i in range(1, 5):
            await self.matched_post(i, "https://garden.example")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [4])
        case, = self.mod.inbox.list()
        self.assertEqual([m["rule"] for m in case["matches"]], ["Message limit", "Repeated links"])
        self.api.api_send_messages.assert_not_awaited()

    async def test_longer_block_is_applied_once_and_history_survives_edits(self):
        self.mod.rules.save(12, dict(words=["gift"], words_action="remove_block", word_block_for=300,
                                     lure_action="remove_block", sites_block_for=86400, escalate=True), 0)
        self.arm()
        await self.matched_post(1, "Free gift https://garden.example")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [1])
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        stats, = self.rook.members.stats()
        self.assertAlmostEqual(stats["until"] - time.time(), 86400, delta=5)
        self.assertEqual((stats["steps"], stats["strikes"], stats["warnings"]), (0, 0, 0))
        self.mod.rules.save(12, {}, 1)
        case, = self.rook.state()["cases"]
        event, = self.rook.members.history()
        self.assertEqual((event["case_id"], event["action"]), (case["id"], "ban"))
        self.assertEqual([(m["rule"], m["action"]) for m in case["matches"]],
                         [("Suspicious links", "Remove + Block · 1 day"), ("Blocked words", "Remove + Block · 5 minutes")])

    async def test_warning_only_shows_matches_once_in_activity(self):
        self.mod.rules.save(12, dict(words=["gift"], words_action="review", lure_action="warn"), 0)
        self.arm()
        await self.matched_post(1, "Free gift https://garden.example")
        self.assertFalse(self.mod.inbox.list())
        event, = self.rook.members.history()
        self.assertEqual([m["rule"] for m in event["matches"]], ["Suspicious links", "Blocked words"])
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()

    async def test_overlapping_media_actions_use_one_consequence_and_correct_timer(self):
        self.mod.rules.save(12, dict(files="remove_warn", extensions=["exe"], file_action="remove_block",
                                     media_block_for=86400, limit=1, rate_action="remove_strike",
                                     rate_block_for=300, escalate=True), 0)
        self.arm()
        await self.matched_post(1, "hello")
        await self.matched_post(2, "", media="file", name="tool.exe")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [2])
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        stats, = self.rook.members.stats()
        self.assertAlmostEqual(stats["until"] - time.time(), 86400, delta=5)
        self.assertEqual((stats["steps"], stats["strikes"], stats["warnings"]), (0, 0, 0))
        self.api.api_send_messages.assert_not_awaited()

    async def test_rate_warning_and_role_specific_exemptions(self):
        self.mod.rules.save(12, dict(limit=1, rate_action="warn", sites_action="remove_block",
                                     blocked=["garden.example"]), 0)
        user, = await self.rook.members.roster(12)
        await self.rook.members.file(12, dict(op="memberSave", mid=31, identity=user["identity"],
                                             skips=["sites"], revision=0))
        self.arm()
        await self.matched_post(1, "https://garden.example")
        await self.matched_post(2, "second")
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("message limit", str(self.api.api_send_messages.await_args))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_disabled_raid_does_not_start_or_leave_a_surge(self):
        now = time.time()
        self.mod.rules.save(12, dict(raid=2), 0)
        for mid in (22, 23):
            self.mod.rules.joined(12, mid, now, now)
        self.assertIn(12, self.mod.rules.raids)
        self.mod.rules.save(12, dict(raid=2, raid_action="off"), 1)
        for mid in (31, 32):
            self.mod.rules.joined(12, mid, now, now)
        self.assertNotIn(12, self.mod.rules.raids)
        await self.matched_post(1, "https://garden.example")
        self.assertFalse(self.mod.inbox.list())

    async def test_similar_action_only_targets_newest_and_stale_posts_do_not_act(self):
        self.mod.rules.save(12, dict(similar_action="remove_warn", blocked=["garden.example"],
                                     sites_action="remove_strike"), 0)
        self.arm()
        await self.matched_post(1, "https://garden.example", age=90)
        for i in (2, 3, 4):
            await self.matched_post(i, f"The garden is open every day at {i}.")
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [4])
        self.api.api_send_messages.assert_awaited_once()
        self.assertIn("small changes", str(self.api.api_send_messages.await_args))
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 0)

    async def word_event(self, number, action, *, confirmed=True, live=True, spelling="T@vr0$"):
        config = dict(words=["tavros"], words_action="off", word_disguises=action,
                      word_block_for=300, escalate=True)
        self.mod.rules.save(12, config, self.mod.rules.get(12)[1])
        if live:
            self.arm()
        entry = message(number, spelling)
        entry["chatItem"]["chatDir"]["groupMember"] = self.member.copy()
        self.chat["chatItems"] = [entry["chatItem"]]
        self.api.api_delete_member_chat_item.return_value = [dict(deletedChatItem=entry)] if confirmed else []
        await self.mod.ingest(entry)
        await self.mod.ingest(entry)
        return entry

    async def test_warn_only_and_combined_word_actions_do_not_double_escalate(self):
        await self.word_event(21, "warn")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()
        await self.word_event(22, "remove_warn")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [22])
        await self.word_event(23, "remove_strike")
        await self.word_event(24, "remove_block")
        stats, = self.rook.members.stats()
        self.assertEqual((stats["warnings"], stats["strikes"], stats["steps"]), (1, 0, 0))
        self.assertAlmostEqual(stats["until"] - time.time(), 300, delta=5)
        self.assertFalse(stats["renameBlock"])
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)
        self.api.api_block_members_for_all.assert_awaited_once_with(12, [31], True)
        card, = self.rook.state()["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (4, 3))
        self.assertEqual([e["action"] for e in card["burst"]["effects"]], ["warn", "ban"])

    async def test_ten_posts_one_strike_then_new_window_at_thirty_seconds(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike", escalate=True), 0)
        self.arm()
        start = time.time()
        for i in range(10):
            with patch("time.time", return_value=start+i*0.25):
                await self.matched_post(i+1, f"Spam {i}")
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 10)
        self.assertEqual(len(self.mod.inbox.list()), 10)
        state = self.rook.state()
        card, = state["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (10, 10))
        self.assertEqual([e["action"] for e in card["burst"]["effects"]], ["strike"])
        self.assertEqual(state["events"], [])
        with patch("time.time", return_value=start+29.99):
            await self.matched_post(11, "spam near boundary")
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 1)
        with patch("time.time", return_value=start+30):
            await self.matched_post(12, "spam at boundary")
        self.assertEqual(self.rook.members.stats()[0]["strikes"], 2)
        self.assertEqual(len(self.rook.state()["cases"]), 2)
        self.api.api_send_messages.assert_not_awaited()

    async def test_warning_only_burst_and_manual_warning_are_independent(self):
        from members import identity, mention
        self.mod.rules.save(12, dict(words=["spam"], words_action="warn"), 0)
        self.arm()
        for i in range(10):
            await self.matched_post(i+1, f"Spam {i}")
        self.api.api_send_messages.assert_awaited_once()
        self.api.api_delete_member_chat_item.assert_not_awaited()
        card, = self.rook.state()["cases"]
        self.assertEqual((card["burst"]["total"], card["burst"]["removed"]), (10, 0))
        await self.rook.members.act(12, dict(action="warn", mid=31, confirm=True, revision=1,
            identity=identity(self.member), mention=mention(self.member), reason="Moderator reminder"))
        self.assertEqual(self.api.api_send_messages.await_count, 2)
        manual, = self.rook.state()["events"]
        self.assertIsNone(manual["case_id"])

    async def test_shared_guard_does_not_promote_a_suppressed_escalation_warning(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike",
                                     limit=1, rate_action="remove", escalate=True), 0)
        self.arm()
        await self.matched_post(1, "spam")
        await self.matched_post(2, "too soon")
        self.api.api_delete_member_chat_item.assert_awaited_with(12, [2])
        self.api.api_send_messages.assert_not_awaited()
        self.assertEqual(self.rook.members.stats()[0]["steps"], 0)
        with patch("time.time", return_value=time.time()+31):
            await self.matched_post(3, "start again")
            await self.matched_post(4, "over limit")
            await self.matched_post(5, "spam again")
        self.api.api_send_messages.assert_awaited_once()
        stats, = self.rook.members.stats()
        self.assertEqual((stats["strikes"],stats["steps"]), (1, 1))
        self.api.api_block_members_for_all.assert_not_awaited()

    async def test_burst_and_cooldown_separate_members_and_groups(self):
        self.mod.rules.save(12, dict(words=["spam"], words_action="remove_strike"), 0)
        self.arm()
        await self.matched_post(1, "spam")
        for gid,mid in ((12,32),(13,31)):
            entry = message(101, "spam", gid=gid, mid=mid)
            row = self.mod.inbox.add(entry["chatInfo"]["groupInfo"],entry["chatItem"]["chatDir"]["groupMember"],
                                     "spam", [101], "words", "spam", time.time())
            self.assertTrue(self.rook.members.reserve_notice(gid,mid,row))
            self.mod.inbox.finish_post(self.mod.inbox.get(row),"automatic")
        self.assertEqual(len(self.rook.state()["cases"]), 3)

    async def test_timeout_does_not_repeat_public_warning_or_stop_removals(self):
        self.api.api_send_messages.side_effect = TimeoutError()
        await self.word_event(41, "remove_warn")
        await self.word_event(42, "remove_warn")
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 2)
        state = self.rook.state()
        self.assertEqual(state["cases"][0]["burst"]["effects"], [])
        self.assertEqual([e["action"] for e in state["events"]], ["failed"])

    async def test_unconfirmed_removal_never_proceeds_to_member_action(self):
        for n, action in enumerate(("remove_warn", "remove_strike", "remove_block"), 11):
            await self.word_event(n, action, confirmed=False)
        self.assertEqual(self.api.api_delete_member_chat_item.await_count, 3)
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        self.assertFalse(self.rook.members.stats())
        self.assertTrue(all(r["error"] for r in self.mod.inbox.list()))

    async def test_confirmed_removal_followup_failure_never_retries_delete(self):
        self.api.api_send_messages.side_effect = TimeoutError()
        await self.word_event(25, "remove_warn")
        self.api.api_delete_member_chat_item.assert_awaited_once()
        self.api.api_send_messages.assert_awaited_once()
        self.assertEqual(self.mod.inbox.list()[0]["status"], "automatic")
        self.assertEqual(self.rook.members.history()[0]["action"], "failed")

    async def test_preview_actions_and_off_are_independent(self):
        for n, action in enumerate(("warn", "remove_strike", "remove_block", "remove_warn"), 1):
            await self.word_event(n, action, live=False)
        self.assertEqual(len(self.mod.inbox.list()), 4)
        self.assertFalse(self.rook.members.stats())
        self.api.api_delete_member_chat_item.assert_not_awaited()
        self.api.api_send_messages.assert_not_awaited()
        self.api.api_block_members_for_all.assert_not_awaited()
        cfg = dict(words=["tavros"], words_action="off", word_disguises="remove_strike")
        for sample, result in (("Tavros", "Allow"), ("Tаvros", "Review"), ("TAVROS T4vros", "Remove + Strike in Live")):
            verdict = await simulate(cfg, dict(kind="text", text=sample))
            self.assertEqual(verdict["action"], result)
        for invalid in [dict(name_grace=1), dict(name_block_for=502), dict(word_block_for=-1),
                        dict(word_disguises="kick"), dict(name_disguises="remove_warn")]:
            with self.assertRaises(ReviewError):
                validate(invalid)

    async def test_automatic_removal_requires_clear_match_enforce_and_live(self):
        cfg = dict(words=["tavros"], words_action="remove")
        self.mod.rules.save(12, cfg, 0)
        self.arm()
        await self.mod.ingest(message(101, "T@vr0$"))
        self.mod.disarm(12)
        self.mod.rules.save(12, dict(cfg, word_disguises="enforce"), 1)
        await self.mod.ingest(message(102, "T@vr0$"))
        self.arm()
        await self.mod.ingest(message(103, "Tаvros"))
        self.api.api_delete_member_chat_item.assert_not_awaited()
        entry = message(104, "T.4.v.r.0.$")
        self.chat["chatItems"] = [entry["chatItem"]]
        self.api.api_delete_member_chat_item.return_value = [dict(deletedChatItem=entry)]
        await self.mod.ingest(entry)
        self.api.api_delete_member_chat_item.assert_awaited_once_with(12, [104])
        self.assertEqual(sum(r["status"] == "pending" for r in self.mod.inbox.list()), 3)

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
