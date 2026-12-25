# Development

Follow the [Windows setup](../README.md#try-the-demo) to create a virtual environment. The isolated demo and tests work without an account or native SimpleX installation.

## Run the checks

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -B -m unittest -v
```

The tests use sample messages, temporary databases, simulated SDK responses and a temporary loopback server. To verify delivery or moderation on real devices, use a separate private group with consenting testers. Keep your own accounts and group data out of screenshots and reports.

## Run modes

Run `app.py` with the virtual environment’s Python interpreter. The default address is `127.0.0.1:18473`.

| Option | Behavior |
| --- | --- |
| `--demo-only` | In-memory groups with no connection option. Use this for public demos. |
| `--demo` | In-memory groups with the option to connect the real profile from Settings. |
| `--connect` | Open the local SimpleX profile and start in Preview. |
| `--open` | Open a browser or reuse a compatible instance already on the port. |
| `--port 18476` | Use a different loopback port. |

Without a mode flag, the first run opens sample groups. If a saved inbox exists, Rook opens it offline. Use just one connected instance per profile.

## Source links

`project.py` identifies the public repository and version. The source link points to the matching Git tag, so it stays valid when the default branch changes. Publish the matching source, build scripts and installation instructions at a freely accessible URL. Keep past release tags available.

For a fork, set `REPOSITORY` and `VERSION` before building. Use `v` followed by the version as your tag, or set `SOURCE_URL` to the correct source location. Run the tests and check **Settings → Source code** and **Test reply** for `/help`.

New bot profiles receive the source link in their short description. Existing profiles keep their saved descriptions on reconnect. When deploying a different build to an existing profile, update its public source link as well. Keep the offer available to anyone who interacts with the bot, including when replies are off. Never include local account data in a source release.

## Build the source archive

```powershell
.\.venv\Scripts\python.exe -B tools\build_release.py
```

The script includes only the files listed in `tools/build_release.py`. Review that list when adding assets or modules. Inspect the resulting archive and test it in an empty folder before distributing it. Never share a zip of your working directory. The `state/` folder contains private account material, even when Live is off.

## Dependencies

The archive contains Rook source and assets. The installer fetches these direct dependencies separately.

| Package | Purpose | License declared by the package |
| --- | --- | --- |
| [simplex-chat 7.1.3](https://pypi.org/project/simplex-chat/7.1.3/) | SimpleX bot SDK | AGPL-3.0-only |
| [aiohttp 3.14.5](https://pypi.org/project/aiohttp/3.14.5/) | Local HTTP server | Apache-2.0 AND MIT |
| [segno 1.6.6](https://pypi.org/project/segno/1.6.6/) | Group invitation QR codes | BSD 3-Clause |

The SDK downloads its native library separately. A fresh installation needs access to PyPI and the SimpleX library releases on GitHub. The direct versions are pinned in `requirements.txt`. Transitive dependencies may change between installations.

The [SimpleX SDK source](https://github.com/simplex-chat/simplex-chat/tree/b7b05a261860395c234528ecb09d31b99d38ec8d/packages/simplex-chat-python) and [native library release](https://github.com/simplex-chat/simplex-chat-libs/releases/tag/core-7.1.3.0) are maintained upstream.
