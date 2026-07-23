# REFLECTION.md

---

## What assumptions did you make?

The biggest assumption was that the bulk export endpoint returns everything even though it has a `page` parameter. I tested it and it gave back all 403 meters in one shot, so I just used that. If I were in production I'd verify this with someone who maintains the portal.

I also assumed the hierarchy data embedded in each meter's export record is accurate and complete. There were a few meters with missing fields — I handled those gracefully rather than crashing, but I didn't dig into why the data was incomplete.

For caching, I went with a 5-minute TTL. That's honestly a guess. Meter metadata probably changes infrequently (installations, decommissioning), but I didn't have any information about actual update frequency, so 5 minutes seemed like a reasonable middle ground.

---

## Which part was the most difficult, and how did you get unstuck?

Two things tripped me up.

**First was the login.** I kept getting `403 Forbidden — Cross-site POST form submissions are forbidden` even though my credentials were correct. I initially thought it was a CSRF token issue and spent time looking for a hidden form field. Eventually I read more carefully and realized SvelteKit blocks cross-site POSTs based on the `Origin` header. Adding `Origin` and `Referer` headers fixed it immediately. Also embarrassingly, the field name is `email`, not `username` — the reference material said `username` but the actual HTML has `email`. I lost probably 20-30 minutes on that.

**Second was the SvelteKit `__data.json` format.** The response isn't a normal JSON object — it's this compact indexed structure where field names and values are stored separately. I had to read the JS bundle code to understand the format. Eventually I wrote a decoder but it's not super clean. I ended up preferring the bulk export data anyway since it's much simpler to work with.

---

## If you had another day, what would you improve?

Honestly, tests. I have zero automated tests right now and that bothers me — especially for the HMAC signing logic, which is easy to get subtly wrong. I'd write pytest tests with mocked HTTP responses.

After that, I'd properly parse the timestamps. Right now they're passed through as `DD/MM/YYYY HH:MM` strings from the portal. That's messy for any consumer trying to sort or compare readings. Parsing them to ISO 8601 with the right timezone (IST = UTC+5:30) would make the API much cleaner.

I'd also look at whether the energy endpoint supports any date range filtering that I might have missed. Right now you just get whatever the portal returns, with no way to request a specific window.

---

## What mistake did you make while solving this?

The field name issue I mentioned above — I wasted real time trying to send `username` instead of `email` because that's what the reference doc said. Should have checked the actual HTML form first before assuming. Lesson learned: always inspect the real thing, don't trust secondary documentation.

Also, I initially tried fetching each meter's detail individually via `/__data.json` to build the hierarchy. That would have been 403 separate HTTP requests. It was only when I found the `/portal/export` endpoint (with the HMAC signing) that I realized I could get everything in one call. I'm glad I kept digging instead of going with the slow approach.

---

## If you were reviewing your own submission, what would you criticise?

No tests at all — that's the obvious one. The signing logic, the data decoder, the cache TTL behaviour — none of it has automated coverage.

The timestamps being passed through as raw strings is sloppy. It's a one-liner fix in Python but I ran out of time.

I'm also using `httpx.Client` (synchronous) inside a FastAPI app (which is async). It works fine for this scale, but it's technically wrong — I should be using `AsyncClient` with `await`. A reviewer who knows FastAPI well would spot that.

And the web dashboard, while I'm happy I built it as a bonus, would look nicer with some real loading states and error handling in the UI instead of just console errors.
