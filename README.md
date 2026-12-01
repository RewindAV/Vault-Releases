# Vault

Vault keeps show files identical on every machine of a show: presentations, video, audio and fonts. It is built by RewindAV / Jip Postma for Mac and Windows.

- **Download:** see [Releases](https://github.com/RewindAV/Vault-Releases/releases/latest). Installed copies update themselves through *This machine → Check for updates*.
- **Integrations:** players and show control can use the local [Vault API](API.md). It tells them which files are complete and current, who changed them, gives the version history and events, and lets them hold a file while it plays.

Every release is signed. Vault installs an update only when the signature in `latest.json.sig` and the checksums match. This repository contains builds and documentation only; the source is private. The *Source code* links GitHub adds to every release hold just this README and the API documentation.
