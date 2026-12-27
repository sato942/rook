# Rook

Rook helps you moderate SimpleX groups from a local web inbox. Review flagged posts, handle reports and set rules for each group. You can try the entire interface with sample messages before connecting a bot.

**[Download Rook 0.2.0 Beta 1](https://github.com/sato942/rook/releases/tag/v0.2.0-beta.1)** · [Installation guide](docs/install.md) · [AGPL-3.0-only](LICENSE)

![Rook’s demo inbox with sample posts from Coffee Club and Design Circle](docs/inbox.png)

**New in 0.2** · [Set penalties per rule](docs/guide.md#escalation), [delay posting for new members](docs/guide.md#new-members) and [respond to sudden waves of joins](docs/guide.md#raid-protection).

## Get started

Run Rook on **one computer**. Open the inbox there or [pair a phone](docs/install.md#use-another-device). The computer running Rook needs to stay on.

- **Desktop** — [Choose a Windows, macOS or Linux build](docs/install.md#desktop). Extract the full archive and open **Rook**.
- **Always on** — [Use Docker](docs/install.md#docker) on a server you control.
- **Python** — [Install the wheel](docs/install.md#python) or use the Windows source steps below.

**Already using Rook?** Stop the old copy and [keep your profile](docs/install.md#keep-your-profile) before changing how you run it.

## Try the demo from Windows source

Extract the source into its own folder. Open PowerShell there and run these commands once.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Start an isolated demo with fictional groups. This mode cannot connect to SimpleX.

```powershell
.\.venv\Scripts\python.exe app.py --demo-only --port 18476 --open
```

Choose **Why flagged** under a message, then **Keep**. Open **Activity** to see your decision. Choose **Settings → Quit Rook** when you finish.

## Connect a group

1. Open **Rook**. For the Windows source setup, run `.\.venv\Scripts\python.exe -m simplex_chat install` once, then double-click **Start Rook.cmd**.
2. Choose **Connect SimpleX → Start in preview**. Skip this if Docker already connected.
3. Create a one-time link and open it privately in your own SimpleX app. Rook uses a separate profile on this computer.
4. Invite Rook to a private test group as **Moderator**. Accept the invitation in Rook’s settings.
5. Open **Rules → Test rules** to see what would happen to a sample message.

| Mode | What happens |
| --- | --- |
| Demo | Sample data only. Reset it in Settings. |
| Preview | Rook receives messages and flags matches. It cannot moderate the group. |
| Live | Rook can remove posts and act on members in the group you enable. Review its rules first. |

**Preview controls moderation.** Group setup actions are real. Automatic replies, private alerts and daily summaries have separate switches and can send messages in Preview. Leave all three off for a silent trial. Restarting Rook turns them and Live off.

## Privacy

Protect the [profile folder](docs/install.md#keep-your-profile). It holds identity keys, chat databases, reviews and notes. Back it up with Rook stopped. Keep the local port private. Remote access is off by default.

Closing the browser leaves Rook running. Use **Settings → Quit Rook** on the host or `docker compose stop`.

[Read the guide](docs/guide.md) for roles, filters, bans, replies and data retention. [Development notes](docs/development.md) cover testing and packaging.

Rook is an independent project built with the [SimpleX Chat Python SDK](https://pypi.org/project/simplex-chat/7.1.3/).

## License and contributions

Copyright © 2026 Rook contributors. Rook is free software under the [GNU Affero General Public License, version 3 only](LICENSE) (`AGPL-3.0-only`). It comes without warranty. Third-party dependencies retain their own licenses.

Find this build’s source in **Settings → Source code**, in the bot’s SimpleX profile and in enabled `/help` replies. If you run a modified version, [update the source links](docs/development.md#source-links) to match it.

[Contributions are welcome](CONTRIBUTING.md). Please use sample data when reporting problems.
