#!/usr/bin/env python3
"""Reference client for the Vault network API (API 1.4): signed requests.

Over the network a key is never sent. Each request carries a proof that names the
certificate of the Vault machine on this very connection, and Vault proves back that it
knows the key. Python 3 standard library only.

  vault-sign.py --key vlt_… GET https://192.168.1.10:47880/api/v1/shares
  vault-sign.py --key vlt_… -o clip.mp4 GET "https://…/api/v1/shares/<id>/content?path=clip.mp4"
  vault-sign.py --key vlt_… --stream --max-time 30 GET "https://…/api/v1/events?share=<id>"
  vault-sign.py --redeem K7Q3-M9XD-P2WA --app "My player" https://192.168.1.10:47880
  vault-sign.py --fingerprint https://192.168.1.10:47880

--status prints only the HTTP status. Exit code 3: the answer did not prove it came from a
real Vault (someone in between, or a wrong key).
"""
import argparse, hashlib, hmac, http.client, json, ssl, sys, time, urllib.parse


def connect(url):
    u = urllib.parse.urlsplit(url)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # the certificate is checked below, by its proof
    c = http.client.HTTPSConnection(u.hostname, u.port or 47880, context=ctx, timeout=30)
    c.connect()
    fp = hashlib.sha256(c.sock.getpeercert(binary_form=True)).hexdigest()
    return c, u, fp


def hm(secret, msg):
    return hmac.new(secret.encode(), msg.encode(), hashlib.sha256).hexdigest()


def norm_code(code):
    c = code.upper()
    for a, b in ((" ", ""), ("-", ""), ("O", "0"), ("I", "1"), ("L", "1")):
        c = c.replace(a, b)
    return c


def main():
    p = argparse.ArgumentParser()
    p.add_argument("method", nargs="?")
    p.add_argument("url")
    p.add_argument("body", nargs="?")
    p.add_argument("--key")
    p.add_argument("--redeem")
    p.add_argument("--app", default="vault-sign.py")
    p.add_argument("--fingerprint", action="store_true")
    p.add_argument("--pin", help="refuse unless the certificate has this SHA-256 fingerprint")
    p.add_argument("-H", "--header", action="append", default=[])
    p.add_argument("-o", "--output")
    p.add_argument("--status", action="store_true")
    p.add_argument("--stream", action="store_true")
    p.add_argument("--max-time", type=float, default=0)
    a = p.parse_args()
    if a.method and a.method.startswith("http"):  # only a URL was given
        a.method, a.url = None, a.method if a.url is None else a.url

    c, u, fp = connect(a.url)
    if a.pin and a.pin.lower() != fp:
        sys.exit("certificate %s is not the pinned one" % fp)
    if a.fingerprint:
        print(fp)
        return

    if a.redeem:  # invite code: send a proof of the code, never the code
        code = norm_code(a.redeem)
        body = json.dumps({"proof": hm(code, "vault-redeem|1|" + fp), "app": a.app})
        c.request("POST", "/api/v1/redeem", body, {"Content-Type": "application/json"})
        r = c.getresponse()
        out = r.read()
        if r.status == 200 and not hmac.compare_digest(r.getheader("X-Vault-Proof", ""), hm(code, "vault-redeem-server|1|" + fp)):
            sys.exit(3)
        print(out.decode())
        return

    secret = hashlib.sha256(a.key.encode()).hexdigest()
    kid = hashlib.sha256(("vault-kid|" + secret).encode()).hexdigest()[:16]
    ts = str(int(time.time()))
    path = u.path + ("?" + u.query if u.query else "")
    method = a.method or "GET"
    sig = hm(secret, "vault-api|1|%s|%s|%s %s" % (fp, ts, method, path))
    h = {"Authorization": "Vault-Sign kid=%s, ts=%s, sig=%s" % (kid, ts, sig), "X-App-Name": a.app}
    for x in a.header:
        k, v = x.split(":", 1)
        h[k.strip()] = v.strip()
    if a.body:
        h["Content-Type"] = "application/json"
    c.request(method, path, a.body, h)
    r = c.getresponse()
    if r.status < 400 and not hmac.compare_digest(r.getheader("X-Vault-Proof", ""), hm(secret, "vault-api-server|1|%s|%s" % (fp, ts))):
        sys.exit(3)  # not a real Vault of this share
    if a.status:
        print(r.status)
        return
    dst = open(a.output, "wb") if a.output else sys.stdout.buffer
    end = time.time() + a.max_time if a.max_time else None
    try:
        while True:
            if end and time.time() > end:
                break
            chunk = r.read1(65536) if a.stream else r.read(1 << 20)
            if not chunk:
                break
            dst.write(chunk)
            dst.flush()
    except (TimeoutError, OSError):
        pass
    if r.status >= 400:
        sys.exit(1)


if __name__ == "__main__":
    main()
