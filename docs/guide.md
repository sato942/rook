# Rook user guide

[Installation and first run](../README.md) · [Permissions](#which-role-does-rook-need) · [Group settings](#group-settings) · [Rules](#rules) · [Local data](#local-data)

## Open the inbox

After setup, double-click **Start Rook.cmd**. It opens the [local inbox](http://127.0.0.1:18473/) and reuses a running instance. To stop the server, choose **Settings → Quit Rook**. Closing the browser alone leaves the bot running.

On a first launch, try the sample groups. Open **Rules**, choose **Coffee Club**, save a blocked phrase and select **Test rules**. You can also practice actions on fictional members. Demo changes disappear on reset, connection or exit.

Rook follows your device’s theme until you use the sun or moon button next to Settings. Your browser remembers your choice.

## Connect to SimpleX

1. Choose **Connect SimpleX → Start in preview**. On first setup, the bot creates a separate SimpleX profile named **Rook** with the orange castle picture. It has no public address.
2. In settings, create a one-time link. Open it in your own SimpleX app using the profile that manages the group. Keep the link private.
3. Invite Rook to a regular group from SimpleX. In Rook settings, choose **Join group** for that invitation. Refresh if needed. Start with **Moderator** for spam moderation. You can also use **Settings → Create group** to create an empty SimpleX group owned by Rook. This requires confirmation and starts in Preview.
4. Stay in **Preview**. Pick your group in **Rules** and try **Test rules**. New matches appear in **Inbox**. **Why flagged** explains what Live would do. To receive a generic reminder, choose your own contact under **Private alerts**. Rook sends at most one per minute. Leave private alerts, daily summaries and automatic replies off for a silent trial.
5. When ready, choose **Enable live** for one group in **Settings**. Review the automatic removals and confirm. **Turn off** returns that group to Preview. Restarting turns off Live, automatic replies, private alerts and daily summaries. Your saved inbox opens offline until you choose **Connect SimpleX**.

Start with a private test group. Rook sees messages received by its own profile. It does not scan old conversations on startup. The interface shows local SDK state. It cannot prove delivery to every group device.

## Which role does Rook need?

Check **Settings → Groups** for Rook’s role in each group. After changing it in SimpleX, use **Check role** or **Settings → Refresh**. Rook cannot promote itself. Keep a trusted human Owner.

| Rook’s role | What works |
| --- | --- |
| Member | Review matches, configure rules and test in Preview. If Rook can post, it can also answer commands when enabled. |
| Moderator | Receive member reports. Enable Live for manual or automatic removal, warnings, private strikes and posting bans. |
| Admin | Also manage Rook’s invitations and group links, decline requests, change roles and remove members. |
| Owner | Also change the group profile, admission, permissions and preferences, grant ownership or delete the group for everyone. |

Moderators can also approve join requests. Rook requires Live for member actions, including private strikes, and changes to existing SimpleX groups. Below Moderator, Live switches off for that group. Restoring access leaves Live off until you enable it again.

## Choosing a group

**Inbox** and **Activity** share a filter. Choose **All groups** or one group. Each post and activity entry names its group.

**Messages**, **Group**, **Rules** and **Members** work on one group at a time. From **All groups**, pick a group first. If you’ve joined just one group or filtered to a specific group, Rook opens it directly. Check the name in the heading. **Switch group** changes the group for these four tabs and leaves your inbox filter alone.

## Group settings

Use **Group** for SimpleX settings and **Rules** for Rook’s moderation filters. For example, turning off files in **Group** applies a SimpleX permission. Selecting **Review** in **Rules** keeps attachments available and brings them to the inbox.

Open a section to read the current values from Rook’s SimpleX profile. Reopen it to pick up recent changes. Rook rechecks the group, role and relevant fields before saving. If the data changed, reopen the section. Changes made in SimpleX may take time to reach Rook. A local confirmation cannot guarantee remote delivery.

| Section | Controls |
| --- | --- |
| Profile & welcome | Name, full name, short description, welcome message, photo and group chat layout |
| Permissions | Direct messages, voice, files and media, SimpleX links, disappearing messages, deletion for everyone, reactions, reports and chats with admins |
| Joining & history | Review new members joining by link and share recent history |
| Manage members | Requests, invitations, roles, hide for Rook, block or unblock for everyone, remove with or without messages |
| Invite someone | Select up to 50 contacts or eligible members of another group that allows direct messages |
| Group link | Create, copy, shorten, share, save a QR code, change the initial role or revoke Rook’s own invitation link |
| Rook preferences | Set up **Automatic replies** separately from Live. Choose how long Rook keeps messages or clear Rook’s history for this group. Other members keep their messages. |
| Advanced → For Rook | Notifications, delivery receipts, favorites, private group nicknames, chat lists and appearance. Private review alerts are separate. |
| Advanced → For the whole group | **Command menu** lets an Owner set up buttons for members. For example, a **Group rules** button can send `/rules` in the group. Choose **Generate from replies** for a draft using Rook’s enabled commands. Review it before replacing existing buttons. |
| Leave or delete | Leave as Rook or delete the group for everyone as Owner |

**Preview** allows inspection and simulation. **Live** also activates group removal rules and resumes posting-ban timers. Review those rules before enabling Live. Rook asks for a typed confirmation for granting Owner, changing an Owner’s access, removing someone with their posts, revoking links, clearing the chat, leaving or deleting.

This integration targets ordinary SimpleX groups. Channels, business chats and other profiles’ device settings, contacts, invitation links and wallpaper files remain separate. Local changes affect the bot profile only. Changing retention or clearing its chat can remove originals needed for pending reviews. Group deletion is irreversible. A posting ban hides posts while the member stays. Removal does not impose a timed rejoin restriction.

Member reports and Chat with admins show their current state as read-only. Receipts are unavailable over the client’s 20-member limit. Choose **Advanced → Chat appearance → Custom** to change profile colors or upload a wallpaper. Rook uses a warm monochrome copy under `state/wallpapers/`. Old copies can remain there after replacement. Changes to chat list names, order or deletion apply across Rook’s profile.

In Settings you can also create an incognito group, decline an invitation, check a group link before joining, or delete the local conversation for a past group. These setup actions are separate from moderation. Joining or creating a group starts it in Preview. Deleting the group can also remove Rook’s local conversation. **Save text copy** in the deletion dialog downloads available message text first, excluding files, deleted posts, reports and support chats. Check the file before deleting.

## Messages and Inbox

- **Messages** searches one group’s local history. Choose a post for details and available edits. Use **More** to refresh. With Live enabled, you can also change read status or select up to 50 posts. A moderator can remove eligible posts by members with their role or a lower one. Staff posts require typed confirmation. Automatic rules still skip staff. The confirmation explains whether removal marks a post as deleted or requests full deletion.
- **Inbox → Reports** searches open SimpleX reports, including those outside the local review window. Open the original to moderate it, or archive the report for Rook or all moderators. Closing only a local review leaves the SimpleX report open.
- **Inbox → Requests** opens pending applications. Moderators can speak with applicants and approve them as Member or Observer. Declining requires Admin.
- **Inbox → Support** shows member conversations with moderators. These replies are shared with group staff. Use **Profile & messages → Direct message** for a separate conversation with one contact. Sending the first message can require a contact invitation.
- **Group → Manage members** offers selection for blocking, unblocking, role changes and removal. Admins can remove messages of former members while SimpleX still has the member record. Open a profile for connection diagnostics and code verification. Compare codes with the person independently.

History and private conversations load on demand. Opening them in Preview does not send a reply or mark them read. Changes to the group, manual replies and moderation actions require Live. Private notes, trust settings, setup and automatic replies work independently.

## Automatic replies

Rook includes a source link with the default and custom `/help` replies. **Test reply** shows the full text without sending a message. Disabling `/help` or turning off replies stops those responses. The bot’s profile and **Settings → Source code** also show where to find the source.

Choose **Group → Automatic replies**. Set the text for `/rules`, `/faq`, `/links` or `/admins`, or choose **Add command**. The default `/help` lists enabled commands. Leave its reply blank to keep the automatic list. **Test reply** shows the output locally. Save each command, then choose **Turn replies on** to let Rook answer publicly in that group. Turning off Live leaves replies unchanged.

Rook matches a complete command in a fresh group text message. It ignores private chats, quotes, forwarded posts, edits and its own messages. It limits replies to one per member every 10 seconds and one per group every two seconds. It skips commands flagged by moderation. Typed commands work without publishing buttons. Publishing or updating the shared SimpleX menu requires Owner and Live.

**Settings → Daily summary** previews the past 24 hours across groups. Choose a private alert contact first. The optional summary uses local computer time and contains counts only. Changing or disabling the alert contact turns off delivery.

## Rules

Choose a group, then one rule. **Review** puts matches in your inbox. **Remove in Live** requests automatic removal of new matches when Live is enabled. Preview cases never get removed automatically.

| Rule | What it checks |
| --- | --- |
| Blocked words | Whole words or phrases in text, captions and filenames. Ignores case. |
| Domains | Allowed and blocked domains include subdomains. Blocks take priority. **Allow only** flags other domains too. |
| Message limit | Posts over the limit per member in a sliding time window. Set messages to 0 to turn off. |
| New members | Links or attachments during the first hours after Rook sees a join. Set hours to 0 to turn off. |
| Images & files | Images and other attachments, including video and voice. Choose file extensions and a size limit. **View preview** opens a thumbnail if available. Rook does not download files or analyze their contents. |
| Repeated links | Four identical HTTP or HTTPS link posts from one member in 30 seconds. Defaults to removal in Live. |
| Similar messages | Review the third near-duplicate from one member in a minute. Checks at least 20 normalized characters, comparing up to 10 recent posts. |
| Raid protection | A configurable number of distinct joins within a minute triggers extra checks for 10 minutes. Review or remove recent arrivals’ links and attachments. |
| Escalation & expiry | Optional warning, timed posting ban and repeat ban or Admin removal. Choose 0 days to keep counts indefinitely. |

**Presets & copy** previews the changes before applying them. Relaxed, Balanced and Strict change limits, new member restrictions, repeats and raid handling. They preserve your lists, file settings and escalation. Custom keeps the current rules for editing. Copying from another group replaces all moderation rules, including escalation and expiry. It leaves member records and replies separate. **What will Rook do?** explains active filters.

Only confirmed automatic removals advance escalation, at most once per member every 30 seconds. The first step warns publicly. The next bans posting temporarily. Subsequent offenses repeat the ban unless you select removal, which requires Admin. Manual strikes and reports never advance these steps. Age limits expire each warning, strike and step separately, even in Preview. Older counts without timestamps start aging at upgrade. Expiring a count does not erase a sent warning or lift a ban.

Custom rules run first. If several match, removal takes priority over review. Approved domains skip the built-in link checks only. Saving rules or changing mode resets the rate and repetition counters.

## Inbox and Members

- **Inbox** also collects member reports, repeated long text and links with common scam phrases. Reports target the quoted post. **Keep** closes a case locally. For linked reports, choose the archive audience or close just the review. Reopen it from **Activity**. **Remove** requires Live and confirmation.
- **Members** opens a searchable list. You can also click an author in the inbox. **Warn in group** sends a public mention. **Add strike** is a private record you can undo. Strikes never trigger a ban automatically.
- **Member history** shows recent actions and reviews. **Private notes** stay on this computer. **Trust this member** skips only the selected rules for this membership. Reports are always checked. You can forgive a warning, undo the last strike, reset escalation or lift a Rook ban in Live. Removing a member or a post cannot be undone.
- **Ban posts** hides posts from the group for 5 minutes, 1 hour, 1 day, 7 days or until lifted. The person stays in the group. Rook uses [SimpleX group blocking](https://simplex.chat/docs/guide/secret-groups.html#blocking-members). It does not prevent rejoining.
- Timers survive a restart. **Unblock due** means Live must be running and connected to lift the ban. Rook retries overdue lifts and leaves blocks set by other moderators alone.
- For automatic and Inbox removal, Rook checks roles and recent originals (up to 200 items). Messages checks selected posts individually. Automatic rules and Inbox removals skip privileged authors, private conversations, support threads, business chats and channels. Check SimpleX before retrying any unconfirmed action.

## Local data

Protect the entire `state/` directory. It contains Rook’s SimpleX identity, keys, contacts and chat databases alongside the inbox. Back it up while Rook is stopped. Deleting it loses the bot identity. No custom database passphrase is configured. Use a trusted, single-user computer with access controls.

Rook keeps inbox entries for seven days after their last change and member activity for seven days. Activity shows up to 300 recent member actions. Join times expire after 30 days. Rules, saved commands, notes, trusted-member exceptions and ban timers persist. Warning and strike counts persist until forgiven or expired. SimpleX manages its own chat databases separately.

The browser loads local assets. Links in flagged messages are displayed as text. The server checks the host, origin and session token for changes. Other software or users on this computer can still reach the interface. Keep it on loopback. Never expose the port through a proxy, public tunnel or port forward.

If you used Scout, keep the original database filenames inside `state/`. Rook uses the same profile and records. Reconnecting preserves the saved SimpleX name and picture.
