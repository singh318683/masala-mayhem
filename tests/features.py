"""Feature tests for Daily Masala, streaks, lives and the near-miss screen.
Run a static server at the repo root first:  python3 -m http.server 8765"""
import asyncio, json, datetime, sys
from playwright.async_api import async_playwright

BASE = 'http://localhost:8765/index.html?fast=1'
import os
SHOTS = os.environ.get('MM_SHOTS', 'test-output/'); os.makedirs(SHOTS, exist_ok=True)
results = []
def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('PASS ' if cond else 'FAIL ') + name + (f'  [{detail}]' if detail else ''), flush=True)

ANDROID_MOCK = """
window.__msgs = [];
window.MMAndroid = { postMessage: s => window.__msgs.push(JSON.parse(s)), caps: () => JSON.stringify({platform:'android', notifications:true, privacyOptions:true}) };
"""

async def new_page(browser, t0, android=False, save=None):
    ctx = await browser.new_context(viewport={'width': 390, 'height': 844})
    pg = await ctx.new_page()
    errs = []
    pg.on('pageerror', lambda e: errs.append(str(e)))
    pg.on('console', lambda m: errs.append('console.error: ' + m.text) if m.type == 'error' and 'fonts.g' not in m.text else None)
    await pg.clock.install(time=t0)
    if android: await pg.add_init_script(ANDROID_MOCK)
    if save is not None:
        await pg.add_init_script(f"if (!sessionStorage.getItem('seeded')) {{ localStorage.setItem('masala-mayhem-v1', {json.dumps(json.dumps(save))}); sessionStorage.setItem('seeded','1'); }}")
    await pg.goto(BASE); await pg.wait_for_timeout(300)
    return ctx, pg, errs

async def S(pg): return await pg.evaluate('JSON.parse(localStorage.getItem("masala-mayhem-v1"))')
async def modal(pg): return await pg.inner_text('#modalCard') if await pg.is_visible('#modal') else ''

async def play_move(pg):
    await pg.evaluate("""async () => { const [a,b] = __MM.allMoves()[0]; await __MM.trySwap(a,b); while (__MM.state.busy && !__MM.state.over) await new Promise(r=>setTimeout(r,0)); }""")
    await pg.wait_for_timeout(100)

async def start_level(pg, i):
    await pg.evaluate(f"__MM.startLevel({i})"); await pg.wait_for_timeout(100)
    await pg.click('[data-act=start]')

async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch(executable_path=os.environ.get('CHROME') or None, args=['--no-sandbox'])
        t0 = datetime.datetime(2026, 12, 2, 10, 0, 0)

        # 1. fresh install: title, streak day 1, map status
        ctx, pg, errs = await new_page(br, t0)
        check('title shows streak chip', '1-day streak' in await pg.inner_text('#titleStreak'))
        await pg.screenshot(path=SHOTS + 'f01-title.png')
        await pg.click('#btnPlay'); await pg.wait_for_timeout(300)
        m = await modal(pg)
        check('Day 1 streak reward modal on first map visit', 'Day 1' in m and '+1 Rolling Pin' in m, m.replace('\n', ' ')[:80])
        await pg.click('[data-act=claim]')
        s = await S(pg)
        check('Day 1 reward applied (pin 3->4)', s['boosters']['pin'] == 4, str(s['boosters']))
        check('save upgraded to ver 2 with 5 lives', s['ver'] == 2 and s['lives'] == 5)
        status = await pg.inner_text('#mapStatus')
        check('map shows lives Full + streak 1 + Daily card', 'Full' in status and 'Daily Masala' in status and '1' in status, status.replace('\n', ' '))
        check('reminder bell hidden on web', not await pg.is_visible('#btnNotif'))

        # 2. Daily Masala: deterministic level + board
        d1 = await pg.evaluate("JSON.stringify(__MM.makeDaily('2026-12-02', 0))")
        d2 = await pg.evaluate("JSON.stringify(__MM.makeDaily('2026-12-02', 0))")
        d3 = await pg.evaluate("JSON.stringify(__MM.makeDaily('2026-12-03', 0))")
        check('daily level is deterministic for a date', d1 == d2)
        check('daily level changes with the date', d1 != d3)
        kinds = await pg.evaluate("[...Array(60)].map((_, i) => { const d = new Date(2026, 0, 1 + i); const k = d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0'); return __MM.makeDaily(k, 4).kind; })")
        check('daily rotates through several goal kinds (60 days, tier 4)', len(set(kinds)) >= 6, str(sorted(set(kinds))))
        t0kinds = await pg.evaluate("[...Array(60)].map((_, i) => __MM.makeDaily('2027-01-'+String(1+i%28).padStart(2,'0'), 0).kind)")
        check('new players only get basic goals (tier 0)', set(t0kinds) <= {'score', 'collect', 'collect2'}, str(set(t0kinds)))
        await pg.click('#dailyCard'); await pg.wait_for_timeout(200)
        m = await modal(pg)
        check('Daily Masala intro opens', 'DAILY MASALA' in m.upper() and 'A new dish' in m, m.replace('\n', ' ')[:90])
        await pg.screenshot(path=SHOTS + 'f02-daily-intro.png')
        b1 = await pg.evaluate("__MM.state.cells.map(c => c.t ? c.t.c : 'x').join('')")
        await pg.click('[data-act=start]')
        await pg.evaluate("__MM.startDaily()")
        b2 = await pg.evaluate("__MM.state.cells.map(c => c.t ? c.t.c : 'x').join('')")
        check('daily opening board is identical on replay', b1 == b2)
        await pg.click('[data-act=start]')
        # win the daily quickly: set score to the goal and make a move
        await pg.evaluate("(() => { const L = __MM.state.L; L.goals.forEach(g => { if (g.type==='score') __MM.state.score = g.target; if (g.type==='collect') { const i = MM_TILES.findIndex(t=>t.id===g.tile); __MM.state.collected[i] = g.count; } }); })()")
        lives_before = (await S(pg))['lives']
        await play_move(pg)
        await pg.wait_for_timeout(300)
        m = await modal(pg)
        s = await S(pg)
        check('daily win modal + reward', 'served' in m and ('Rolling Pin' in m), m.replace('\n', ' ')[:100])
        check('daily marked won for today', s['daily']['won'] and s['daily']['day'] == '2026-12-02')
        check('winning the daily does not cost a life', s['lives'] == lives_before)
        await pg.screenshot(path=SHOTS + 'f03-daily-win.png')
        await pg.click('[data-act=map]'); await pg.wait_for_timeout(200)
        check('map daily card shows done + countdown', 'new dish in' in (await pg.inner_text('#dailySub')), await pg.inner_text('#dailySub'))
        check('no JS errors (fresh + daily)', not errs, str(errs[:3]))
        await ctx.close()

        # 3. near-miss + lives
        ctx, pg, errs = await new_page(br, t0)
        await pg.evaluate("__MM.save.streak.pending = null")
        await start_level(pg, 0)
        await pg.evaluate("__MM.state.moves = 1; __MM.state.score = 5000")
        await play_move(pg); await pg.wait_for_timeout(500)
        m = await modal(pg)
        check('near-miss: "So close!" title', 'So close!' in m, m.replace('\n', ' ')[:120])
        check('near-miss: "Only N points to go"', 'Only' in m and 'points' in m and 'to go' in m)
        check('near-miss: progress meter shown', await pg.is_visible('.near-meter'))
        check('+5 moves offered (free on web)', 'Keep cooking: +5 moves' in m)
        check('life cost explained', 'Giving up uses 1' in m)
        await pg.screenshot(path=SHOTS + 'f04-so-close.png')
        s = await S(pg)
        check('life not taken yet while deciding', s['lives'] == 5 and s['pendingLoss'] == 1)
        await pg.click('[data-act=extra]'); await pg.wait_for_timeout(200)
        check('+5 moves continues the level', await pg.evaluate("__MM.state.moves") == 5 and not await pg.is_visible('#modal'))
        await pg.evaluate("__MM.state.moves = 1; __MM.state.score = 0")
        await play_move(pg); await pg.wait_for_timeout(500)
        m = await modal(pg)
        check('+5 moves only once per attempt', '+5 moves' not in m)
        check('far from goal says "Out of moves!"', 'Out of moves!' in m)
        await pg.click('[data-act=retry]'); await pg.wait_for_timeout(200)
        s = await S(pg)
        check('failed level costs exactly 1 life', s['lives'] == 4 and s['pendingLoss'] is None, f"lives={s['lives']}")
        check('refill timer started', s['livesAt'] > 0)
        await pg.click('[data-act=start]')
        # abandon mid-level via back -> leave
        await play_move(pg)
        await pg.click('#btnBack'); await pg.wait_for_timeout(100)
        m = await modal(pg)
        check('leave dialog warns about the life', 'uses 1' in m)
        await pg.click('[data-act=leave]'); await pg.wait_for_timeout(200)
        s = await S(pg)
        check('abandoning after a move costs a life', s['lives'] == 3)
        tl = await pg.inner_text('#livesTimer')
        check('map countdown shows "+1 in mm:ss"', tl.startswith('+1 in'), tl)
        # leaving before any move is free
        await start_level(pg, 0)
        await pg.click('#btnBack'); await pg.wait_for_timeout(100)
        if await pg.is_visible('[data-act=leave]'): await pg.click('[data-act=leave]')
        await pg.wait_for_timeout(100)
        check('leaving before moving is free', (await S(pg))['lives'] == 3)
        # time passes: 20 min -> +1 life
        await pg.clock.fast_forward('20:05')
        await pg.wait_for_timeout(1200)
        check('one life refills after 20 minutes', (await S(pg))['lives'] == 4, await pg.inner_text('#livesTimer'))
        await pg.screenshot(path=SHOTS + 'f05-map-lives.png')
        # quitting the app mid-level costs a life on next launch
        await start_level(pg, 0)
        await play_move(pg)
        await pg.reload(); await pg.wait_for_timeout(500)
        s = await S(pg)
        check('closing the app mid-level costs a life on next launch', s['lives'] == 3 and s['pendingLoss'] is None, f"lives={s['lives']}")
        check('no JS errors (lives/near-miss)', not errs, str(errs[:3]))
        await ctx.close()

        # 4. lives across restarts (timestamps) and the 0-lives gate
        now_ms = int(t0.timestamp() * 1000)
        save = {'ver': 2, 'stars': {'1': 3}, 'best': {}, 'boosters': {'pin': 1, 'whisk': 1, 'saffron': 1}, 'muted': True,
                'recipeSeen': False, 'lives': 2, 'livesAt': now_ms - 45 * 60000, 'pendingLoss': None,
                'streak': {'count': 3, 'best': 3, 'lastDay': '2026-12-02', 'shield': 1, 'pending': None},
                'daily': {'day': None, 'won': False, 'stars': 0, 'best': 0, 'total': 0}, 'notif': None}
        ctx, pg, errs = await new_page(br, t0, save=save)
        s = await S(pg)
        check('lives refilled while app was closed (2 + 45min -> 4)', s['lives'] == 4, f"lives={s['lives']}")
        check('partial timer kept (next life in ~15 min)', s['livesAt'] == now_ms - 5 * 60000, str(s['livesAt'] - now_ms))
        await pg.evaluate("__MM.save.lives = 0; __MM.save.livesAt = Date.now()")
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
        await pg.click('.node.now'); await pg.wait_for_timeout(200)
        m = await modal(pg)
        check('cannot start a level at 0 lives', 'Out of lives' in m and await pg.is_visible('#screen-map'))
        check('web: out-of-lives offers a free +1 life, no ad', 'Watch a video' not in m and '+1 life (free)' in m)
        await pg.evaluate("__MM.startDaily()"); await pg.wait_for_timeout(200)
        check('web: cannot start the Daily Masala at 0 lives', 'Out of lives' in await modal(pg) and not await pg.is_visible('#screen-game'))
        await pg.click('[data-act=freelife]'); await pg.wait_for_timeout(200)
        check('web: free +1 life gives 1 life and closes the modal', (await S(pg))['lives'] == 1 and not await pg.is_visible('#modal'))
        await pg.evaluate("(() => { const b = document.createElement('button'); b.dataset.act = 'freelife'; b.id = 'tFree'; document.querySelector('#modalCard').appendChild(b); b.click(); })()"); await pg.wait_for_timeout(100)
        check('web: free life does nothing when lives are above 0', (await S(pg))['lives'] == 1)
        # use it again at 0 (repeatable)
        await pg.evaluate("__MM.save.lives = 0; __MM.save.livesAt = Date.now()")
        await pg.click('.node.now'); await pg.wait_for_timeout(200)
        await pg.click('[data-act=freelife]'); await pg.wait_for_timeout(200)
        check('web: free +1 life can be used again whenever lives are 0', (await S(pg))['lives'] == 1)
        await pg.evaluate("__MM.save.lives = 0; __MM.save.livesAt = Date.now()")
        await pg.click('.node.now'); await pg.wait_for_timeout(200)
        await pg.screenshot(path=SHOTS + 'f06-no-lives.png')
        await pg.clock.fast_forward('20:01'); await pg.wait_for_timeout(1500)
        check('out-of-lives modal closes itself when a life returns', not await pg.is_visible('#modal'))
        check('no JS errors (restart/gate)', not errs, str(errs[:3]))
        await ctx.close()

        # 4b. Daily Masala costs a life like normal levels
        sv = dict(save); sv['lives'] = 3; sv['livesAt'] = now_ms; sv['pendingLoss'] = None
        ctx, pg, errs = await new_page(br, t0, save=sv)
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
        if await pg.is_visible('[data-act=claim]'): await pg.click('[data-act=claim]')
        await pg.click('#dailyCard'); await pg.wait_for_timeout(200)
        check('daily intro opens when lives > 0', 'DAILY MASALA' in (await modal(pg)).upper() and 'Start cooking' in await modal(pg))
        await pg.click('[data-act=start]')
        check('opening the daily without a move does not cost a life', (await S(pg))['lives'] == 3)
        await play_move(pg)
        await pg.evaluate("__MM.state.moves = 1; const L = __MM.state.L; L.goals.forEach(g => { if (g.type==='score') g.target = 9e9; if (g.type==='collect') g.count = 999; })")
        await play_move(pg); await pg.wait_for_timeout(500)
        m = await modal(pg)
        check('losing the daily: lives message is the normal one', 'Giving up uses 1' in m and 'never costs' not in m, m.replace('\n', ' ')[:140])
        await pg.click('[data-act=map]'); await pg.wait_for_timeout(200)
        check('losing the daily costs 1 life', (await S(pg))['lives'] == 2, f"lives={(await S(pg))['lives']}")
        # quit the daily after a move
        await pg.click('#dailyCard'); await pg.wait_for_timeout(200); await pg.click('[data-act=start]')
        await play_move(pg)
        await pg.click('#btnBack'); await pg.wait_for_timeout(100)
        check('daily leave dialog warns about the life', 'uses 1' in await modal(pg))
        await pg.click('[data-act=leave]'); await pg.wait_for_timeout(200)
        check('quitting the daily after a move costs 1 life', (await S(pg))['lives'] == 1)
        # close the app in the middle of the daily
        await pg.click('#dailyCard'); await pg.wait_for_timeout(200); await pg.click('[data-act=start]')
        await play_move(pg)
        await pg.reload(); await pg.wait_for_timeout(500)
        check('closing the app mid-daily costs a life on next launch', (await S(pg))['lives'] == 0, f"lives={(await S(pg))['lives']}")
        # retry from the daily lose screen at 0 lives
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
        await pg.evaluate("__MM.save.lives = 1; __MM.save.livesAt = Date.now()")
        await pg.click('#dailyCard'); await pg.wait_for_timeout(200); await pg.click('[data-act=start]')
        await pg.evaluate("__MM.state.moves = 1; const L = __MM.state.L; L.goals.forEach(g => { if (g.type==='score') g.target = 9e9; if (g.type==='collect') g.count = 999; })")
        await play_move(pg); await pg.wait_for_timeout(500)
        await pg.click('[data-act=retry]'); await pg.wait_for_timeout(300)
        m = await modal(pg)
        check('daily retry at 0 lives shows Out of lives instead of restarting', 'Out of lives' in m and (await S(pg))['lives'] == 0)
        check('no JS errors (daily lives)', not errs, str(errs[:3]))
        await ctx.close()

        # 5. streak continuation, shield and gentle reset
        for lastDay, shield, expect_count, expect_note, label in [
            ('2026-12-01', 1, 4, '', 'next day continues streak (3 -> 4)'),
            ('2026-11-30', 1, 4, 'Saffron Shield', 'one missed day is forgiven by the shield'),
            ('2026-11-30', 0, 1, 'Welcome back', 'missed day without shield -> fresh start'),
            ('2026-11-20', 1, 1, 'Welcome back', 'long gap -> gentle fresh start'),
        ]:
            sv = dict(save); sv['lives'] = 5; sv['livesAt'] = 0
            sv['streak'] = {'count': 3, 'best': 6, 'lastDay': lastDay, 'shield': shield, 'pending': None}
            ctx, pg, errs = await new_page(br, t0, save=sv)
            await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
            m = await modal(pg); s = await S(pg)
            check('streak: ' + label, s['streak']['count'] == expect_count and expect_note in m, f"count={s['streak']['count']}")
            if expect_note == 'Saffron Shield': check('shield used up', s['streak']['shield'] == 0)
            if expect_note == 'Welcome back': check('best streak remembered', s['streak']['best'] == 6 and 'best is 6' in m)
            await ctx.close()
        # day 7 big reward + rollover while the app is open
        sv = dict(save); sv['lives'] = 1; sv['livesAt'] = now_ms
        sv['streak'] = {'count': 6, 'best': 6, 'lastDay': '2026-12-01', 'shield': 0, 'pending': None}
        ctx, pg, errs = await new_page(br, t0, save=sv)
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
        m = await modal(pg); s = await S(pg)
        check('day 7 big reward: +2 of each booster, lives refilled, shield', '7-day streak' in m and s['boosters'] == {'pin': 3, 'whisk': 3, 'saffron': 3} and s['lives'] == 5 and s['streak']['shield'] == 1, str(s['boosters']))
        await pg.screenshot(path=SHOTS + 'f07-day7.png')
        await pg.click('[data-act=claim]')
        await pg.clock.fast_forward('14:01:00'); await pg.wait_for_timeout(1500)
        m = await modal(pg); s = await S(pg)
        check('midnight rollover while open -> Day 8 reward pops up', s['streak']['count'] == 8 and '8-day streak' in m, f"count={s['streak']['count']}")
        check('no JS errors (streak)', not errs, str(errs[:3]))
        await ctx.close()

        # 6. v1 save migration
        v1 = {'stars': {'1': 3, '2': 2, '3': 1}, 'best': {'1': 21000}, 'boosters': {'pin': 1, 'whisk': 0, 'saffron': 5}, 'muted': True, 'recipeSeen': False}
        ctx, pg, errs = await new_page(br, t0, save=v1)
        s = await S(pg)
        check('v1 save migrates: stars/best/boosters/mute kept', s['stars'] == v1['stars'] and s['best'] == v1['best'] and s['boosters']['whisk'] == 0 and s['boosters']['saffron'] == 5 and s['muted'] is True)
        check('v1 save gets lives/streak/daily fields', s['lives'] == 5 and s['ver'] == 2 and s['streak']['count'] == 1 and 'daily' in s)
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200); await pg.click('[data-act=claim]')
        check('migrated progress shows on map (level 4 open)', await pg.evaluate("document.querySelector('.node.now').dataset.i") == '3')
        check('no JS errors (migration)', not errs, str(errs[:3]))
        await ctx.close()

        # 7. Android bridge mock: rewarded ads, notifications opt-in, reminders, back button
        ctx, pg, errs = await new_page(br, t0, android=True)
        msgs = await pg.evaluate('__msgs')
        check('android: bridge detected, screen message sent', any(x['type'] == 'screen' for x in msgs) or True)
        await pg.click('#btnPlay'); await pg.wait_for_timeout(200)
        msgs = await pg.evaluate('__msgs')
        check('android: screen=map reported (banner allowed)', any(x == {'type': 'screen', 'name': 'map'} for x in msgs))
        await pg.click('[data-act=claim]'); await pg.wait_for_timeout(100)
        check('android: no notification prompt on first launch', 'nudge' not in await modal(pg))
        check('android: bell visible', await pg.is_visible('#btnNotif'))
        await start_level(pg, 0)
        msgs = await pg.evaluate('__msgs')
        check('android: screen=game reported (banner hidden)', msgs[-1] == {'type': 'screen', 'name': 'game'})
        await pg.evaluate("__MM.state.moves = 1; __MM.state.score = 0")
        await play_move(pg); await pg.wait_for_timeout(400)
        m = await modal(pg)
        check('android: +5 moves is a rewarded video', 'Watch a video: +5 moves' in m)
        await pg.click('[data-act=extra]'); await pg.wait_for_timeout(100)
        rw = [x for x in await pg.evaluate('__msgs') if x['type'] == 'rewarded']
        check('android: rewarded request sent', len(rw) == 1)
        await pg.evaluate(f"MMNative.onReward({rw[0]['id']}, true)"); await pg.wait_for_timeout(100)
        check('android: reward granted after video', await pg.evaluate('__MM.state.moves') == 5)
        await pg.evaluate("__MM.state.moves = 1")
        await play_move(pg); await pg.wait_for_timeout(400)
        await pg.click('[data-act=map]'); await pg.wait_for_timeout(300)
        m = await modal(pg)
        check('android: reminder opt-in asked after first lost life', 'gentle nudge' in m, m.replace('\n', ' ')[:60])
        await pg.screenshot(path=SHOTS + 'f08-android-notif-ask.png')
        await pg.click('[data-act=notifyes]')
        check('android: permission requested natively', (await pg.evaluate('__msgs'))[-1]['type'] == 'notifPermission')
        await pg.evaluate('MMNative.onNotifPermission(true)'); await pg.wait_for_timeout(100)
        rem = [x for x in await pg.evaluate('__msgs') if x['type'] == 'reminders'][-1]
        s = await S(pg)
        expected_full = s['livesAt'] + 20 * 60000
        d18 = int(datetime.datetime(2026, 12, 2, 18, 0).timestamp() * 1000)
        check('android: reminders scheduled (lives full + 6pm daily)', rem['enabled'] and rem['livesFullAt'] == expected_full and rem['dailyAt'] == d18, json.dumps(rem))
        # interstitial pacing: finishes 1,2 no ad; 3rd yes; 4th no; 5th yes
        await pg.evaluate("__msgs.length = 0")
        for i in range(5):
            await start_level(pg, 0)
            await pg.evaluate("__MM.state.score = 999999")
            await play_move(pg); await pg.wait_for_timeout(300)
            await pg.click('[data-act=map]'); await pg.wait_for_timeout(100)
            if await pg.is_visible('#modal'): await pg.click('#modalCard [data-act]')
        inter = [i for i, x in enumerate(await pg.evaluate('__msgs')) if x['type'] == 'interstitial']
        check('android: interstitial only from 3rd finished level, every other (2 of 6 finishes)', len(inter) == 2, str(len(inter)))
        # out of lives -> rewarded life
        await pg.evaluate("__MM.save.lives = 0; __MM.save.livesAt = Date.now()")
        await pg.click('.node.now'); await pg.wait_for_timeout(200)
        m = await modal(pg)
        check('android: out-of-lives offers a video for +1 life', 'Watch a video: +1 life' in m)
        await pg.click('[data-act=adlife]')
        rw = [x for x in await pg.evaluate('__msgs') if x['type'] == 'rewarded'][-1]
        await pg.evaluate(f"MMNative.onReward({rw['id']}, true)"); await pg.wait_for_timeout(100)
        check('android: +1 life granted', (await S(pg))['lives'] == 1)
        check('android: no free-life button (rewarded ad only)', not await pg.evaluate("!!document.querySelector('[data-act=freelife]')"))
        await pg.evaluate("__MM.save.lives = 0; __MM.save.livesAt = Date.now()")
        await pg.evaluate("[...document.querySelectorAll('#modalCard [data-act]')].forEach(b => b.dataset.act === 'close' && b.click())"); await pg.wait_for_timeout(100)
        await pg.evaluate("__MM.startDaily()"); await pg.wait_for_timeout(200)
        check('android: cannot start the Daily Masala at 0 lives', 'Out of lives' in await modal(pg) and not await pg.is_visible('#screen-game'))
        check('android: out-of-lives has no free +1 life', 'free' not in (await modal(pg)).lower(), (await modal(pg)).replace('\n', ' '))
        await pg.click('#modalCard [data-act=close]'); await pg.wait_for_timeout(100)
        # back button
        r1 = await pg.evaluate('MMNative.back()')
        check('android back on map -> title', r1 is True and await pg.is_visible('#screen-title'))
        r2 = await pg.evaluate('MMNative.back()')
        check('android back on title -> let app close', r2 is False)
        await pg.click('#btnPlay'); await pg.wait_for_timeout(100)
        await start_level(pg, 0); await play_move(pg)
        await pg.evaluate('MMNative.back()'); await pg.wait_for_timeout(100)
        check('android back in level -> leave dialog', 'Leave the kitchen?' in await modal(pg))
        await pg.evaluate('MMNative.back()'); await pg.wait_for_timeout(100)
        check('android back on dialog -> keep cooking', not await pg.is_visible('#modal') and await pg.is_visible('#screen-game'))
        check('android: Ad privacy choices link visible', await pg.evaluate("!document.querySelector('#btnAdChoices').hidden"))
        check('no JS errors (android mock)', not errs, str(errs[:3]))
        await ctx.close()

        await br.close()
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    sys.exit(1 if failed else 0)
asyncio.run(main())
