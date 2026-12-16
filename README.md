# Kew Cricket Club – player records site

A small website that lets anyone search every Kew player's career, and shows
honour boards that update themselves each week from Play Cricket.

## What's in here

| File | What it is |
|---|---|
| `index.html` | The website (search, player profiles, honour boards, this season's leaders) |
| `data/players.json` | Every player and every season row – what the website reads |
| `data/meta.json` | Date of the last update, current season, anything to check |
| `build/base.json` | Club history to the end of the last completed season (2025/26) |
| `build/teams.json` | Which Play Cricket teams count, and which are skipped (juniors) |
| `build/update.py` | Fetches the current season from Play Cricket and rebuilds `data/` |
| `.github/workflows/update.yml` | Runs the update every Monday at 8:30 am |
| `.github/workflows/close-season.yml` | Run by hand once a year to lock in the finished season |

## One-time setup (about 20 minutes, free)

1. **Create a GitHub account** for the club at github.com (free).
2. **Create a repository** called `kew-stats` (Public) and upload every file and
   folder in this package (drag the folder contents onto "uploading an existing file").
   The `.github` folder is hidden on a Mac – press Cmd+Shift+. in Finder to see it.
3. **Turn on the website**: repository Settings → Pages → Source: "Deploy from a branch",
   Branch: `main`, folder `/ (root)` → Save. After a minute the site is live at
   `https://<account>.github.io/kew-stats/`.
4. **Turn on the weekly update**: Settings → Actions → General → Workflow permissions →
   "Read and write permissions" → Save. To test, open the Actions tab → "Weekly stats
   update" → "Run workflow".

## Putting it on kewcc.com.au (Squarespace)

**Option A – its own address (recommended).** Use `stats.kewcc.com.au`:
- In GitHub: Settings → Pages → Custom domain → `stats.kewcc.com.au` → Save.
- In Squarespace: Settings → Domains → kewcc.com.au → DNS settings → Add record:
  Type `CNAME`, Host `stats`, Data `<account>.github.io`.
- Add a "Player records" link to the Squarespace menu pointing to `https://stats.kewcc.com.au`.

**Option B – honour boards inside the existing Honour Board page.** Replace the typed
text with a Code Block containing:

```html
<iframe src="https://stats.kewcc.com.au/#board" style="width:100%;height:1500px;border:0" title="Kew CC honour boards"></iframe>
```

`#board` shows just the four honour boards; names open the player's page in a new tab.
A single player can be linked directly, e.g. `https://stats.kewcc.com.au/#player-1732`
(the number is the player ID shown on their page).

## Each week (automatic)

Every Monday the update fetches every counting Kew team's player stats for the current
season, adds them to the history, and re-ranks the honour boards. Nothing to do.

`data/meta.json` lists anything worth a look under `"check"`:
- **New player added** – someone not seen before. If they're an existing player under a
  different name (e.g. "Will" vs "William"), add a line to `alias` in `build/base.json`
  mapping their Play Cricket id to the existing player ID.
- **Team not in teams.json** – a new team name on Play Cricket. Add a rule to
  `build/teams.json` saying which XI it counts as, or leave it out to skip it.

## At season end (once a year, April)

After the last finals have been entered on Play Cricket, open the Actions tab →
"Close the season (run once in April)" → "Run workflow". That fetches the final figures
and locks the finished season into `build/base.json`, so the next summer starts fresh.
It is also the moment to rebuild the printed reports (profiles, honour board PDF).

## Notes on the figures

- History to 2025/26 comes from the club's rebuilt player profiles (former club database
  to 2020/21, Play Cricket from 2021/22), with 2005/06 from the 84th Annual Report.
- Vets, LOC, T20 and ECA (5th/6th/7th XI, B/C Turf) games from 2007/08 come from Play Cricket.
  All senior teams count for every player; junior teams and the JG Craig Shield do not.
- Overs before 2021/22 are whole overs, as printed in the old club reports.
- Play Cricket's player figures come from the public data feed behind its website. It
  is free but not an official service, so it could change; if the weekly update starts
  failing, ask the association for an official PlayHQ API key.
- Players who have hidden their name on Play Cricket are left out.
