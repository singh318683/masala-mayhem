# Masala Mayhem — The Ghats of Varanasi

A match-3 spice puzzle game. Region 1 travels up the Varanasi ghats — Assi, Tulsi, Kedar — to the Ganga Aarti finale at Dashashwamedh.

Plain HTML, CSS and JavaScript. No build step, no dependencies, so it deploys to Vercel as a static site.

## Play locally
Open `index.html` in a browser, or run any static server in this folder, for example:

```
npx serve .
```

## What's in Region 1
- **12 levels** across 4 ghats, with an intro card and tip for each new mechanic
- **Tiles:** paan leaf, saffron, cardamom, fennel, rose petals, red chili
- **Specials**
  - 2×2 square → **Mortar & Pestle** (clears 3×3)
  - 4 in a line → **Rolling Pin** (clears the row or column)
  - 5 in a line, L or T → **Tadka Burst** (clears 5×5 and scatters Masala Dabba wildcards)
  - Swap two specials together to fire both
- **Obstacles:** unlit diyas (match on them), marigold garlands (lock a tile), clay kulhads (crack with adjacent matches), Ganga currents (rows drift right after each move)
- **Boosters:** Rolling Pin, Whisk (shuffle), Saffron Drop (turns one spice into Rolling Pins). You earn one after every win.
- Stars, a scrolling ghat map, saved progress (browser storage), synthesized sound
- Region reward: a **Malaiyo** recipe card

## Coming back every day
- **Daily Masala** — a new puzzle every calendar day, built from the date (everyone at the same progress gets the same level and opening board). It only uses mechanics the player has already met on the map, costs a life like the other levels (lost or quit after a move, or closing the game mid-puzzle), and the first win of the day gives +1 Rolling Pin and +1 Whisk (+1 Saffron Drop for 3 stars).
- **Daily streak** — open the game on consecutive days for a reward (Day 7: +2 of every booster, lives refilled and a Saffron Shield). The shield forgives one missed day; a longer gap starts a fresh streak and the best streak is remembered. Shown on the title screen and the map.
- **Lives** — 5 lives, one comes back every 20 minutes (timestamps, so it keeps counting while the game is closed). A life is used only when a level is lost or abandoned after making a move (closing the app mid-level counts too). At 0 lives nothing can be started, including the Daily Masala. In the apps a short video gives +1 life; on the website the "Out of lives" box has a free "+1 life" button instead (only when lives are 0, can be used again whenever lives reach 0).
- **"So close!"** — running out of moves shows how near you got (progress per goal and overall, "Only 3 diyas left!") and offers +5 moves once per attempt: free on the website, a rewarded video in the apps.

Tunables: `lifeRefillMinutes` and `dailyReminderHour` can be added to `MM_CONFIG` in `levels.js`. Saves stay in `localStorage` under `masala-mayhem-v1`; older saves are upgraded in place (stars, scores and boosters are kept).

## Files
| File | Purpose |
|---|---|
| `index.html` | Screens: title, map, game |
| `style.css` | All styling and animation |
| `levels.js` | Tiles, 12 level definitions, config (edit levels here) |
| `game.js` | Match engine, specials, obstacles, boosters, map, save |
| `android/` | Android app (Kotlin + WebView + AdMob) — see `android/README-Android.md` |
| `ios/` | iOS app (SwiftUI + WKWebView + AdMob) — see `ios/README-iOS.md` |
| `scripts/sync-web.sh` | Copies the root web files into `ios/MasalaMayhem/web` (`--check` to verify). Android copies them at build time. |

After changing the game, run `scripts/sync-web.sh` so the iOS copy matches. `android/`, `ios/` and `scripts/` are excluded from the Vercel deploy (`.vercelignore`).

## Editing levels
Each level in `levels.js` has an 8×8 `layout`:

```
.  normal    X  no cell     D  diya
g  garland   G  garland ×2  a/b  diya + garland
k  kulhad    K  kulhad ×2
```

Plus `moves`, `colors` (5 or 6), `goals`, `stars` thresholds and optional `currents` (row numbers).

To link the recipe card to a video, set `recipeLink` in `MM_CONFIG` at the top of `levels.js`.

## Deploy
Push this folder to a GitHub repo, then in Vercel choose **Add New → Project**, import the repo and click **Deploy**. Leave the framework preset as **Other**; there is no build command.
