# Vault API v1

Vault keeps show files (presentations, video, audio, fonts) identical on every machine of a show. This API lets software on the same machine use Vault. Examples are a media player, a presentation player or show control. Through it you can:

- know **which files are complete and current**, and play only those;
- see **who changed a file, when, and with what role**, plus all older versions;
- get **events** when something changes;
- **hold** a file while you play it, so Vault never replaces it under a running show.

The API follows these rules:

- **On the same machine it works right away.** No key, no setup.
- **From another machine it uses HTTPS, plus a one-time approval or the share key.** Show files are confidential, so the API is never open to whoever happens to be on the same network.
- **Read-only, apart from holds.** It never changes, adds or deletes files.

---

## Getting started

### An app on the same machine as Vault

Call `http://127.0.0.1:47800/api/v1/…`. That's all.

```bash
curl -H "X-App-Name: My Player" http://127.0.0.1:47800/api/v1/shares
```

- **Name your app.** Send `X-App-Name: <your app>`. Vault lists your app with the machines of each share it uses, so the operator can see who uses the API.
- **Port.** If 47800 is taken, Vault uses the next free port, up to 47819. The current port is always in `api.json` in Vault's data folder:
  - macOS: `~/Library/Application Support/ShowSync/data/api.json`
  - Windows: `%APPDATA%\ShowSync\data\api.json`

  The folder keeps its old name so that existing installations keep their settings.
- **Not from web pages.** Requests from a web page in a browser (they carry an `Origin` header) are refused without a key. A random website must not be able to read show files through the visitor's browser. A web-based player gets access like an app on another machine (below).

### An app on another machine

1. **Find Vault.** Send the UDP broadcast `VAULT?` to port **47880**. Every Vault machine on the network answers:

   ```json
   { "app": "Vault", "id": "T7YAU4U7MMAK", "name": "Host Jip", "version": "0.10.3",
     "api": "1.1", "port": 47880, "fingerprint": "96f4942c…" }
   ```

   You can also enter the address by hand: Vault shows its addresses under *This machine → Integrations*.
2. **Connect over HTTPS** to `https://<address>:47880/api/v1/…`. Each Vault machine has its own certificate, not issued by a public authority.
   - Check its SHA-256 fingerprint against the one from discovery and pin it, instead of accepting any certificate.
   - With curl, `-k` skips the check; fine for testing only.
3. **Get access** in one of three ways. Each gives access to **one share**: the one the code, invite or key belongs to.

   An app is a client of the share like a machine: it is in the share's signed member list. Your key therefore works on **every** Vault machine of the share. If the machine you use goes away, continue on another one (find it with `VAULT?`). The key stays the same.

   **a. App code.** The operator clicks **App code** in the *Machines* tab of a share; Vault shows six digits. The code is valid for 10 minutes and can be used once.

   ```bash
   curl -k -X POST https://192.168.1.10:47880/api/v1/redeem -d '{"code":"596231","app":"Resolume Arena"}'
   # → {"key":"vlt_…","share":{"id":"fa0f89ca3b0f","name":"Breakout 1"}}
   ```

   - Store the key and send it with every request: `Authorization: Bearer vlt_…`.
   - Wrong codes count toward the attempt limit. After many wrong codes from anywhere, Vault cancels all open codes, so guessing does not pay.

   **b. Be invited.** Your app announces itself, and Vault invites it into a share like a machine.
   - Make an ed25519 key pair once and keep it. Your app's id is made from the public key:
     `"app-"` + the first 8 bytes of SHA-256(raw 32-byte public key), as hex (for example `app-3f9a0c…`, 20 characters). Nobody can use your id without your key.
   - Every few seconds, send a UDP packet to port 47880 (broadcast, or directly to a Vault machine):
     `VAULT-APP {"name":"Media Server","pub":"<base64 ed25519 public key>"}` (an `id` in the packet is ignored).
   - Your app then appears under **Nearby** in the *Machines* tab of each share, with **Invite**. The invite is for that one share.
   - Meanwhile, every few seconds, collect the invite: `POST /api/v1/invite` with `{"id":"app-…","ts":<unix ms>,"sig":"<base64 signature of vault-invite:app-…:<ts>>"}`.
   - The answer is one of:
     - `{"status":"waiting"}`: no invite yet;
     - `{"status":"approved","key":"vlt_…"}`: your key, once;
     - `{"status":"added"}`: you were invited into another share; keep using your key.
   - The signature proves the request comes from the app that announced itself, so another machine cannot collect the invite.

   **c. Use the share key.** An app that has the share's network key (the key machines join with) can send it as `Authorization: Bearer <share key>`. It then sees that one share, like an extra machine. No approval is needed: whoever has the share key may join the share anyway.

**Limits**
- 20 failed attempts per minute per address cause a pause of one minute (HTTP `429`).
- The network API, discovery and announcements answer only nearby addresses: private ranges (10.x, 172.16–31.x, 192.168.x, fc00::/7), link-local, 100.64.0.0/10 (Tailscale and similar) and the subnets of the machine's own network ports. From the internet they do not answer.
- Discovery and announcements: at most 4 packets per second per address. At most 4 announced apps per address are kept.
- At most 8 open event streams and `wait` requests at once per app key, 128 in total (HTTP `429` above that).
- At most 32 connections at once per address to the network API. Request headers up to 16 KB; a request must arrive within 10 seconds.

**Requests and responses**
- Every response is JSON, except `/content`.
- With a key, CORS is open (`*`), so browser-based players can work.

**Errors**
- Errors have the shape `{"error": {"code": "...", "message": "..."}}`.
- They use these HTTP statuses: `400` bad request, `401` no access, `403` wrong host, `404` not found, `405` wrong method, `429` too many.

---

## Concepts

| Term | Meaning |
|---|---|
| **Share** | A folder that is kept in sync between machines. One machine can be in several shares. |
| **Path** | A file's path inside its share, always with `/`, e.g. `Plenary/Opening.pptx`. |
| **localPath** | The full path of the file on this machine. Open this one. |
| **rev** | Content id of the version on this machine. It changes with every new version, so it is fine for caches. |
| **Role** | What a machine may do in a share: `host`, `admin`, `moderator`, `edit` or `receive` (receive only). |

### File states

| `state` | Meaning | `ready` | `latest` |
|---|---|---|---|
| `synced` | The newest version is here. | ✓ | ✓ |
| `syncing` | A newer version is being downloaded; the previous complete version is still in place. | ✓ | ✗ |
| `update-waiting` | A newer version is downloaded but waits, because the file is open or held. | ✓ | ✗ |
| `conflict` | Changed on several machines at once and an operator has not chosen yet. The file in place is complete. | ✓ | ✓ |
| `incoming` | Not on this machine yet. | ✗ | ✗ |

The two booleans mean:

- **`ready`**: a complete, playable file is at `localPath`. Vault never writes into a file in place; a new version replaces the old one in one step. A file that is `ready` is therefore never half-written.
- **`latest`**: that file is also the newest version known.

---

## Endpoints

### `GET /api/v1/info`
Open: needs no access, also over the network.
```json
{ "app": "Vault", "version": "0.10.3", "api": "1.1",
  "machine": { "id": "GHYICYMOJVEC", "name": "PPT 2" } }
```

### `GET /api/v1/shares`
All shares on this machine.
```json
[{ "id": "fa0f89ca3b0f", "name": "Show", "folder": "/Users/op/Desktop/Show",
   "state": "synced", "role": "edit" }]
```
The share `state` is one of `synced`, `syncing`, `update`, `attention`, `conflict` or `waiting`.

### `GET /api/v1/shares/{share}`
One share, in the same shape as above.

### `GET /api/v1/shares/{share}/files?prefix=Plenary/`
All files, or the ones under `prefix`.
```json
[{
  "path": "Plenary/Opening.pptx",
  "localPath": "/Users/op/Desktop/Show/Plenary/Opening.pptx",
  "size": 28488, "modified": 1795997688523,
  "rev": "614d922ce22fcdb7937593ccd729442ff6829e316c1400ccac3679bf5b2bfabb",
  "state": "synced", "ready": true, "latest": true,
  "changedBy": { "id": "CR3ESEPPFKY6", "name": "Host Jip", "role": "host" },
  "changedAt": 1795997688600,
  "held": false
}]
```
Times are Unix milliseconds:
- `modified` is the file's own time (the save).
- `changedAt` is when Vault registered the change.

### `GET /api/v1/shares/{share}/file?path=…`
A single file, in the same shape as above.

To wait for a file, add `wait`. The request then returns as soon as the condition is met, or after `timeout` seconds (default 30, maximum 300) with the current state:
- `wait=ready`: return when the file is ready.
- `wait=latest`: return when the file is ready **and** the newest version.

```bash
curl -H "Authorization: Bearer $KEY" \
  "http://127.0.0.1:47800/api/v1/shares/fa0f89ca3b0f/file?path=Opening.pptx&wait=latest&timeout=60"
```

### `GET /api/v1/shares/{share}/content?path=…`
The file itself, for apps on other machines that cannot read `localPath`.
- Supports `Range` requests, so players can seek or resume a download.
- Its `ETag` is the `rev`.
- You only get a complete version (`ready`); never a half-synced file.

```bash
curl -k -H "Authorization: Bearer vlt_…" -o Walk-in.mp4 \
  "https://192.168.1.10:47880/api/v1/shares/fa0f89ca3b0f/content?path=Video/Walk-in.mp4"
```

### `GET /api/v1/shares/{share}/versions?path=…`
Older versions of a file, newest first. These include versions that lost a conflict (`label`: `"Conflict <machine>"`).
```json
[{ "id": "Opening~20261130-003454~Conflict PPT 2.pptx", "label": "Conflict PPT 2",
   "replaced": 1795995294000, "size": 28492,
   "localPath": "/Users/op/Desktop/Show/.showsync/versions/Opening~20261130-003454~Conflict PPT 2.pptx" }]
```
Treat these as read-only. To restore a version, use the Vault app.

### `GET /api/v1/shares/{share}/machines`
The machines in the share, with their status and role.
```json
[{ "id": "GHYICYMOJVEC", "name": "PPT 2", "me": true, "online": true, "state": "synced", "role": "edit" },
 { "id": "CR3ESEPPFKY6", "name": "Host Jip", "me": false, "online": true, "state": "synced", "role": "host" }]
```

### `POST /api/v1/shares/{share}/holds`
Keep a file as it is on this machine, for example while it plays.

- Body: `{"path": "Opening.pptx", "seconds": 3600, "reason": "Playing"}`.
- `seconds` is at most 86400, default 3600.
- While a hold is active, a newer version waits as `update-waiting` and goes in as soon as the hold ends. Nothing is lost.
- It only affects this machine.

```json
{ "id": "c118c90435ee4645", "share": "fa0f89ca3b0f", "path": "Opening.pptx",
  "until": 1795997808171, "by": "Media player", "reason": "Playing" }
```
Files that are open in PowerPoint or Keynote are protected automatically; holds are for players that do not lock their files.

### `GET /api/v1/holds`
All active holds on this machine (with a share key: only those in that share). A hold made by an app on another machine protects the file **on this Vault machine**.

### `DELETE /api/v1/holds/{id}`
End your own hold, for example when playback stops. Holds also end by themselves when `until` passes, and when the key is revoked.

### `GET /api/v1/events?share={share}`
A stream of changes as Server-Sent Events (`text/event-stream`). `share` is optional.

| Event | Data |
|---|---|
| `hello` | `{"api":"1.0","version":"…"}` on connect |
| `file.added` | `{"share", "file"}`: a new file (it may still be `incoming`) |
| `file.changed` | `{"share", "file"}`: a new version, or another state |
| `file.ready` | `{"share", "file"}`: the newest version is now complete on this machine. **This is the one to listen to before you (re)load media.** |
| `file.conflict` | `{"share", "file"}`: changed on several machines; an operator chooses in Vault |
| `file.resolved` | `{"share", "file"}`: a choice was made |
| `file.removed` | `{"share", "path"}` |
| `share.state` | `{"share", "state"}` |
| `share.removed` | `{"share"}`: this app no longer has access to that share |
| `access.ended` | `{"message"}`: this app no longer has any access; the stream closes |

`file` has the same shape as in `/files`. A comment line keeps the connection open every 15 seconds.

```js
// Browser or Node (with an EventSource that supports headers, e.g. the "eventsource" package)
const es = new EventSource("http://127.0.0.1:47800/api/v1/events", {
  headers: { "X-App-Name": "My Player" } });   // from another machine: https://<address>:47880 + Authorization
es.addEventListener("file.ready", e => {
  const { share, file } = JSON.parse(e.data);
  console.log("ready:", file.path, "from", file.changedBy?.name);
});
```

```python
# Python, on the same machine as Vault: play only complete, current files, and hold them while playing
import requests
API = "http://127.0.0.1:47800/api/v1"; H = {"X-App-Name": "My Player"}
share = requests.get(f"{API}/shares", headers=H).json()[0]["id"]
f = requests.get(f"{API}/shares/{share}/file", params={"path": "Walk-in.mp4", "wait": "latest"}, headers=H).json()
if f["ready"]:
    hold = requests.post(f"{API}/shares/{share}/holds", json={"path": f["path"], "seconds": 7200, "reason": "Playing"}, headers=H).json()
    play(f["localPath"])
    requests.delete(f"{API}/holds/{hold['id']}", headers=H)
```

---

## Good practice for players

- Only play files with `ready: true`. Use `latest: true` (or `wait=latest`) when you need the newest version.
- Reload media on `file.ready` events, not on file-system watchers: those also see Vault's temporary files.
- Hold the file you are playing and release the hold when you stop.
- A file in `conflict` is complete and playable. Show the operator that a choice is pending; don't choose yourself.
- Never write into a share folder from your player. Changes go through the operator's normal tools, so Vault records who changed what.

---

## Stability promise

`v1` only grows. New fields and endpoints may be added; existing ones are not renamed, removed or changed in meaning. Ignore fields you don't know. A breaking change would get a new path (`/api/v2/`), and v1 would keep working next to it.

## Changelog

| API | Vault | Change |
|---|---|---|
| 1.0 | 0.10.1 | First version: info, shares, files (with wait), versions, machines, holds, events. |
| 1.1 | 0.10.3 | Works without a key on the same machine. Network access over HTTPS with discovery (UDP 47880), pairing (`/pair`) or the share key. New: `/content`. |
| 1.1 | 0.10.5 | Apps are network clients of a share: approved, listed and removed with the machines, per share. |
| 1.1 | 0.10.7 | Invites: apps announce themselves (`VAULT-APP` on UDP 47880) and collect their invite with `/invite`. |
| 1.3 | 0.10.13 | Hardening. An announced app's id is made from its public key (the `id` in the packet is ignored). Network API and discovery answer only nearby addresses. Limits on connections, open event streams and waits, header size and slow clients. Event streams share one file list per second. |
| 1.2 | 0.10.12 | Apps are in the share's signed member list: one key works on every machine of the share, and adding or removing an app reaches every machine. |
| 1.2 | 0.10.11 | Removing an app takes effect at once: its open event streams end (`share.removed`, `access.ended`) and its holds in that share end. |
| 1.2 | 0.10.9 | Access per share with an app code (`/redeem`), an invite or the share key. Asking for access (`/pair`) is gone: access is always given by the operator, for one share. |
