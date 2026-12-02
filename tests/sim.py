"""Difficulty simulation: a heuristic bot (no boosters, no +5 moves) plays each level N times.
RANDOMNESS = share of moves picked at random (0 = greedy "expert", 0.6 = "casual").
Usage: python3 sim.py [N] [daily-days (0 = story levels)] [randomness]"""
import os, asyncio, json, sys
from playwright.async_api import async_playwright
N = int(sys.argv[1]) if len(sys.argv) > 1 else 10
DAYS = int(sys.argv[2]) if len(sys.argv) > 2 else 0
RAND = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
BOT = r"""
async ([level, runs, randomness]) => {
  const M = window.__MM, out = [];
  const waitIdle = async () => { while (M.state.busy && !M.state.over) await new Promise(r => setTimeout(r, 0)); };
  for (let run = 0; run < runs; run++) {
    if (typeof level === 'number') M.startLevel(level); else M.startLevel(-1, level);
    document.querySelector('#modal').classList.add('hidden'); M.state.busy = false;
    let lastMoves = M.state.moves;
    const L = M.state.L;
    const want = new Set(L.goals.filter(g => g.type === 'collect').map(g => window.MM_TILES.findIndex(t => t.id === g.tile)));
    let guard = 0;
    while (!M.state.over && guard++ < 200) {
      const G = M.state, moves = M.allMoves();
      if (!moves.length) break;
      let best = null, bestScore = -1;
      for (const [a, b] of moves) {
        M.swapData(a, b);
        const { runs: rs, squares } = M.findMatches();
        M.swapData(a, b);
        const cells = new Set(); rs.forEach(r => r.cells.forEach(k => cells.add(k))); squares.forEach(s => s.cells.forEach(k => cells.add(k)));
        let sc = cells.size + Math.random() * 1.5;
        if (rs.some(r => r.cells.length >= 4) || squares.length) sc += 3;
        if (rs.some(r => r.cells.length >= 5)) sc += 4;
        if (G.cells[a].t.s && G.cells[b].t.s) sc += 8;
        for (const k of cells) {
          const c = G.cells[k];
          if (c.diya === 1) sc += 3;
          if (c.g) sc += 3;
          if (c.t && want.has(c.t.c)) sc += 1;
          const r0 = Math.floor(k / 8), c0 = k % 8;
          for (const [dr, dc] of [[1,0],[-1,0],[0,1],[0,-1]]) { const rr = r0+dr, cc = c0+dc; if (rr>=0&&rr<8&&cc>=0&&cc<8 && G.cells[rr*8+cc].k > 0) sc += 2; }
        }
        if (sc > bestScore) { bestScore = sc; best = [a, b]; }
      }
      if (Math.random() < randomness) best = moves[Math.floor(Math.random() * moves.length)];
      lastMoves = G.moves;
      await M.trySwap(best[0], best[1]);
      await waitIdle();
    }
    const won = M.state.L.goals.every(g => M.state.goalStatus ? true : true) && /served|complete|aarti/i.test(document.querySelector('#modalCard').innerText);
    out.push({ won, movesLeft: won ? lastMoves - 1 : 0, progress: Math.round(M.goalProgress() * 100), total: L.moves });
  }
  return out;
}
"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=os.environ.get('CHROME') or None, args=['--no-sandbox'])
        ctx = await b.new_context(viewport={'width': 390, 'height': 844})
        pg = await ctx.new_page()
        errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto('http://localhost:8765/index.html?fast=1'); await pg.wait_for_timeout(300)
        # unlock everything so daily tiers can be tested
        await pg.evaluate("Object.assign(__MM.save, {streak: Object.assign(__MM.save.streak, {pending:null})})")
        async def report(name, res):
            w = [r for r in res if r['won']]; l = [r for r in res if not r['won']]
            ml = sorted(r['movesLeft'] for r in w)
            tight = sum(1 for r in w if r['movesLeft'] <= 3)
            near = sum(1 for r in l if r['progress'] >= 70)
            print(f"{name:28s} moves={res[0]['total']:2d} win {len(w):2d}/{len(res)}  movesLeft@win {ml}  tight(<=3) {tight}/{len(w)}  lossProgress {[r['progress'] for r in l]} near(>=70%) {near}/{len(l)}", flush=True)
        if DAYS == 0:
            for i in range(12):
                res = await pg.evaluate(BOT, [i, N, RAND])
                await report(f"L{i+1}", res)
        else:
            import datetime
            for tier in (0, 1, 2, 3, 4):
                for d in range(DAYS):
                    key = (datetime.date(2026, 12, 1) + datetime.timedelta(days=d)).isoformat()
                    lvl = await pg.evaluate(f"__MM.makeDaily('{key}', {tier})")
                    res = await pg.evaluate(BOT, [lvl, N, RAND])
                    await report(f"T{tier} {key} {lvl['kind']}", res)
        print('errors', errs[:5])
        await b.close()
asyncio.run(main())
