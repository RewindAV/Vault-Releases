# Vault API v1

Vault keeps show files (presentations, video, audio, fonts) identical on every machine of a show. This API lets software on the same machine use Vault. Examples are a media player, a presentation player or show control. Through it you can:

- know **which files are complete and current**, and play only those;
- see **who changed a file, when, and with what role**, plus all older versions;
- get **events** when something changes;
- **hold** a file while you play it, so Vault never replaces it under a running show.

The API follows these rules:

- **Local only.** It listens on `127.0.0.1` and is never reachable from the network.
- **Read-only, apart from holds.** It never changes, adds or deletes files.

---

## Getting started

1. **Create a key.** In Vault go to **This machine → Integrations**, type a name (for example "Media player") and click **Add integration**. Copy the key (`vlt_…`); it is shown only once. You can revoke it there at any time.
2. **Find the port.** It is `47800`. If that port is taken, Vault uses the next free one, up to 47819. The current port is always in `api.json` in Vault's data folder:
   - macOS: `~/Library/Application Support/ShowSync/data/api.json`
   - Windows: `%APPDATA%\ShowSync\data\api.json`

   The folder keeps its old name so that existing installations keep their settings. The file looks like this:

   ```json
   { "port": 47800, "url": "http://127.0.0.1:47800/api/v1/", "version": "1.0" }
   ```
3. **Call the API.** Send the key with every request:

```bash
curl -H "Authorization: Bearer vlt_yourkey" http://127.0.0.1:47800/api/v1/info
```

**Requests and responses**
- Every response is JSON.
- Use `127.0.0.1` or `localhost` as host. Other host names are refused, to protect against DNS rebinding.
- CORS is open (`*`), so a web-based player can call the API from a browser. The key is the protection, not cookies.

**Errors**
- Errors have the shape `{"error": {"code": "...", "message": "..."}}`.
- They use these HTTP statuses: `400` bad request, `401` no or unknown key, `403` wrong host, `404` not found, `405` wrong method, `429` too many holds.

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
```json
{ "app": "Vault", "version": "0.10.1", "api": "1.0",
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
All active holds on this machine, from every integration.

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

`file` has the same shape as in `/files`. A comment line keeps the connection open every 15 seconds.

```js
// Browser or Node (with an EventSource that supports headers, e.g. the "eventsource" package)
const es = new EventSource("http://127.0.0.1:47800/api/v1/events", {
  headers: { Authorization: "Bearer " + KEY } });
es.addEventListener("file.ready", e => {
  const { share, file } = JSON.parse(e.data);
  console.log("ready:", file.path, "from", file.changedBy?.name);
});
```

```python
# Python: play only complete, current files, and hold them while playing
import json, requests
API = "http://127.0.0.1:47800/api/v1"; H = {"Authorization": "Bearer vlt_yourkey"}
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
