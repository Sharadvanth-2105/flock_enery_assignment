# PROTOCOL.md — How the Urja Portal actually works

I spent the first 1–1.5 hours just poking around the portal in DevTools and reading the JS to understand how it works before writing any code. Here's what I found.

---

## Tech stack

The portal is a **SvelteKit** app — I could tell from the Svelte logo in the favicon and the `__data.json` pattern in the network tab. It uses something called `better-auth` for sessions (that's what the cookie name gives away).

---

## Login / Authentication

**Endpoint**: `POST /login`

**Form fields**: `email` and `password` (not `username` — cost me some time initially)

The tricky part: SvelteKit blocks cross-site form submissions by default. If you POST to `/login` without the right headers you just get:

```
403 Forbidden — Cross-site POST form submissions are forbidden
```

The fix was adding these two headers to make the request look like it came from the portal itself:
```
Origin: https://urja-ops.flockenergy.tech
Referer: https://urja-ops.flockenergy.tech/login
```

Once that's done, a successful login gives back:
```json
{"type": "redirect", "status": 303, "location": "/meters"}
```
...and sets a session cookie: `__Secure-better-auth.session_token`. That cookie needs to go on every subsequent request.

---

## Internal API endpoints I found

I found these by reading through the minified SvelteKit JS bundles (`/_app/immutable/nodes/*.js`). The frontend calls these from browser JavaScript — they're not documented anywhere.

### Meter search
```
GET /portal/meters/search?q={query}&page={page}
```
Returns 20 meters per page. Fields: `meterId`, `serialNo`, `make`, `phaseType`, `installStatus`, `dtCode`. Total of 403 meters.

### Meter energy / consumption
```
GET /portal/meters/{meterId}/energy
```
Returns half-hourly readings. One quirk: `kwh`, `kvah`, and `voltR` come back as **strings**, not numbers. I parse them to floats in the API.

### Meter location
```
GET /portal/meters/{meterId}/geo
```
Returns `latitude` and `longitude` also as strings. Same quirk.

### Distribution Transformers
```
GET /portal/dts?page={page}
```
20 per page, 40 total. Has `code`, `name`, `feederCode`, `capacityKva`.

### Bulk export (the interesting one)
```
GET /portal/export?page=1
Headers:
  x-timestamp: {unix_timestamp}
  x-signature: {hmac_sha256_hex}
```

This endpoint requires a signed request. I found the signing logic by reading `nodes/4.2Bgc2kUI.js` in the bundle. It:
1. Fetches a signing secret from `GET /portal/keys`
2. Builds a message: `"GET\n/portal/export\npage=1\n{timestamp}"`
3. Signs it with HMAC-SHA256 using the secret

In Python:
```python
import hmac, hashlib, time
timestamp = str(int(time.time()))
message = "\n".join(["GET", "/portal/export", "page=1", timestamp]).encode()
secret = signing_secret.encode()
signature = hmac.new(secret, message, hashlib.sha256).hexdigest()
```

The export returns **all 403 meters** in a single response, with hierarchy and geo already embedded per meter. This is much faster than fetching each meter individually. I'm using this as the main sync path.

---

## Meter detail page data
```
GET /meters/{meterId}/__data.json
Header: x-sveltekit-invalidated: 01
```

This is a SvelteKit server-load endpoint. The format is a bit weird — it's a compact indexed array, not a normal JSON object. `data[0]` is a map of field names to array positions, and the values live at those positions. I wrote a decoder for it but honestly the bulk export gives you cleaner data.

---

## Network hierarchy

Each meter has a 7-level hierarchy embedded in its export record:
```
Zone → Circle → Division → Subdivision → Substation → Feeder → DT → Meter
```

- 3 zones in the dataset
- 40 DTs
- 403 meters total

---

## Quirks I noticed

- Numeric values (`kwh`, `kvah`, `voltR`, `latitude`, `longitude`) are all JSON strings, not numbers — you have to parse them
- The `page` param on `/portal/export` seems ignored; it always returns everything
- Timestamps are `DD/MM/YYYY HH:MM` format — no timezone info
