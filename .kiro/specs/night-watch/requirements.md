# Night Watch — Requirements (EARS)

## Glossary
- **Site**: a pond with a Ghostwater result file `sites/<id>.json`.
- **Check**: one Scout → Analyst → Scribe run.
- **New scene**: a Sentinel-2 L2A item with cloud cover below 70% dated after the site's last check.

## Requirements

1. WHEN a check is requested, THE Scout SHALL query Earth Search STAC once per site, using a small bounding box, collection `sentinel-2-l2a`, and `eo:cloud_cover < 70`.
2. THE Scout SHALL count only scenes dated after the site's `last_checked` time (or the result file's modification time if the site was never checked).
3. WHEN a site has at least one new scene, THE Scout SHALL add it to the queue; WHEN it has none, THE Scout SHALL leave it out.
4. IF a STAC request fails for a site, THEN THE Scout SHALL record the error for that site and continue with the next site.
5. THE check SHALL process at most N queued sites, taking those with the highest inspection priority first.
6. THE Analyst SHALL re-run the Ghostwater engine only for queued sites and SHALL keep the previous verdict before the engine overwrites it.
7. WHEN the new verdict set differs from the previous one, THE Analyst SHALL record a verdict change with the from and to values and the number of new scenes.
8. IF the engine fails for a site, THEN THE Analyst SHALL mark the site failed, keep its previous verdict, and continue.
9. THE Scribe SHALL write a digest that states how many sites were re-checked and lists each verdict change in plain language.
10. THE Scribe SHALL use the exact verdict wording from `voice-and-ethics.md` and SHALL show evidence counts and confidence next to a verdict.
11. THE system SHALL NOT output any banned word (fraud, scam, corrupt, fake, theft, cheat, scandal) in digests, queue notes, errors or UI copy.
12. WHEN a check is started, THE backend SHALL return a run id immediately and SHALL expose run status at `GET /api/apps/ghostwater-nightwatch/runs/<id>`.
13. THE backend SHALL expose `/health`, `GET .../sites`, `GET .../digests` and `POST .../check`.
14. THE backend SHALL store state in a JSON file in the app data directory and SHALL write it atomically.
15. THE UI SHALL show a watchlist sorted by inspection priority, a "Run night watch now" button, the latest digest and a verdict-change timeline.
16. THE UI SHALL show "Contains modified Copernicus Sentinel data 2017–2026".
17. THE app manifest SHALL declare a weekly cron (`every: 604800`) whose message asks the crew to run the night watch.
18. FOR ALL verdict pairs (a, b), THE diff SHALL be absent when a equals b, and diff(b, a) SHALL swap the from and to of diff(a, b).
