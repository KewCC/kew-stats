"""Kew Cricket Club player records - weekly update.

Reads the club's history (build/base.json, every player and season to the end of the
last completed season), fetches the current season's player stats for every counting
Kew team from Play Cricket, and writes the two files the website reads:

  data/players.json   one record per player: [key, player id, name, debut, rows]
  data/meta.json      when it was updated, the current season, and anything to check

Usage:
  python build/update.py                 weekly update (run by GitHub Actions)
  python build/update.py --close-season  at season end: fold the finished season into
                                         base.json so next summer starts fresh
"""
import json, re, sys, os, time, datetime, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
B = "https://grassrootsapiproxy.cricket.com.au"
SUFFIX = "jsconfig=eccn%3Atrue"
ORDER = ['Firsts', 'Seconds', 'Thirds', 'Fourths', 'Fifths', '6ths (Juniors)', 'Veterans', 'LOC', 'ECA XI', 'Twenty20', "Women's"]


def path(*p): return os.path.join(ROOT, *p)
def load(p, default=None):
    try:
        with open(path(p)) as f: return json.load(f)
    except FileNotFoundError:
        return default
def save(p, obj, compact=True):
    with open(path(p), 'w') as f:
        json.dump(obj, f, separators=(',', ':') if compact else None, indent=None if compact else 1)


def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "KewCC-stats/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode()
                return json.loads(body) if body.strip() else None
        except urllib.error.HTTPError as e:
            if e.code in (204, 404): return None
            if i == tries - 1: raise
        except Exception:
            if i == tries - 1: raise
        time.sleep(2 * (i + 1))


def stats(kind, org, sid, tid):
    out, off = [], 1
    while True:
        d = get(f"{B}/participants/organisations/{org}/{kind}-statistics?seasonId={sid}&teamId={tid}&offset={off}&limit=100&{SUFFIX}")
        ps = (d or {}).get('participants', [])
        if not ps: break
        out += ps; off += len(ps)          # offset is a record index, not a page number
        if len(ps) < 100: break
    return out


def label_for(name, cfg, grade=''):
    n = (name or '').strip()
    for r in cfg.get('grade_rules', []):          # e.g. women's teams, which Play Cricket just calls "Kew CC"
        if re.search(r['match'], grade or ''): return r['label'], 'ok'
    if re.search(cfg['exclude'], n): return None, 'excluded'
    for r in cfg['rules']:
        if re.search(r['match'], n): return r['label'], 'ok'
    return None, 'unknown'


def norm(n):
    n = n.strip()
    if n.isupper() or n.islower() or n.split(',')[0].isupper():
        n = ', '.join(w.strip().title() for w in n.split(','))
    return n


def combine(rows):
    g = {}
    for r in rows:
        k = (r[0], r[1])
        if k in g:
            a = g[k]
            for i in (2, 3, 4, 5, 7, 8, 9, 10): a[i] += r[i]
            a[6] = max(a[6], r[6])
        else:
            g[k] = list(r)
    return sorted(g.values(), key=lambda r: (r[0], ORDER.index(r[1]) if r[1] in ORDER else 99))


def juniors(org, s, year, teams, cfg):
    """This season's junior (ECA U9-U16) leaders - kept separate from the senior records."""
    rx = cfg.get('junior_grade', r'(?i)\bU ?(9|1[0-6])(?!\d)'); skip = cfg.get('junior_exclude', r'(?i)craig')
    jt = {}
    for t in teams:
        g = (t.get('grade') or {}).get('name', '') or ''
        m = re.search(rx, g)
        if m and not re.search(skip, g + ' ' + (t.get('name') or '')): jt[t['id']] = 'U' + m.group(1)
    agg, names, lab_m = {}, {}, {}
    for tid, lab in jt.items():
        bat = {p['id']: p for p in stats('batting', org, s['id'], tid)}
        bowl = {p['id']: p for p in stats('bowling', org, s['id'], tid)}
        for pid in set(bat) | set(bowl):
            rec = bat.get(pid) or bowl.get(pid); nm = norm(rec['name']); sn, _, gn = nm.partition(', '); nm = sn + (', ' + gn[:1].upper() + gn[1:] if gn else '')
            if set(nm.replace(',', '').replace(' ', '')) <= {'*'}: continue
            b = bat.get(pid, {}).get('statistics') or {}; w = bowl.get(pid, {}).get('statistics') or {}
            m = max(b.get('matches', 0), w.get('matches', 0))
            a = agg.setdefault(pid, [0] * 9); names[pid] = nm
            for i, v in enumerate([m, b.get('battingInnings', 0), b.get('battingNotOuts', 0), b.get('battingAggregate', 0), 0,
                                   w.get('bowlingBalls', 0), w.get('bowlingMaidens', 0), w.get('bowlingRuns', 0), w.get('bowlingWickets', 0)]):
                a[i] += v or 0
            a[4] = max(a[4], b.get('battingHighScore', 0) or 0)
            if m > lab_m.get(pid, (-1, ''))[0]: lab_m[pid] = (m, lab)
    hs, bb = [], []
    for pid in agg:
        for m in get(f"{B}/scores/players/{pid}/match-performances?seasonId={s['id']}&{SUFFIX}") or []:
            if not any(tm.get('id') in jt for tm in m.get('teams', [])): continue
            for bi in m.get('battingStatistics') or []:
                if bi.get('runsScored') is not None: hs.append([pid, bi['runsScored']])
            for wi in m.get('bowlingStatistics') or []:
                if (wi.get('wicketsTaken') or 0) > 0: bb.append([pid, wi['wicketsTaken'], wi.get('runsConceded') or 0])
    hs.sort(key=lambda x: -x[1]); bb.sort(key=lambda x: (-x[1], x[2]))
    P = lambda pid: [names[pid], lab_m[pid][1]]
    save('data/juniors.json', dict(season=year, teams=sorted(set(jt.values()), key=lambda x: int(x[1:])),
                                   players=[P(pid) + agg[pid] for pid in agg],
                                   best=dict(hs=[P(x[0]) + x[1:] for x in hs[:10]], bb=[P(x[0]) + x[1:] for x in bb[:10]])))
    print(f"Juniors: {len(agg)} players from {len(jt)} teams.")


def main(close=False):
    base = load('build/base.json'); cfg = load('build/teams.json')
    cur = load('build/current.json', {}) or {}
    org = cfg['org_id']; through = base['through']
    players = base['players']                       # [pid, name, debut, rows]
    alias = base['alias']; alias.update(cur.get('alias', {}))
    new_players = cur.get('new_players', [])        # [pid, name, debut] created this season
    known = {p[0]: p for p in players}
    for p in new_players: known.setdefault(p[0], [p[0], p[1], p[2], []])

    seasons = (get(f"{B}/fixturesladders/organisations/{org}/seasons?{SUFFIX}") or {}).get('seasons', [])
    target = None
    for s in seasons:
        m = re.search(r'(\d{4})/\d{2}', s.get('name', ''))
        if m and int(m.group(1)) == through + 1: target = (s, int(m.group(1)))
    if not target:
        print("No season after", through, "on Play Cricket yet - nothing to fetch."); rows_by = {}; year = through + 1
    else:
        s, year = target
        teams = get(f"{B}/fixturesladders/organisations/{org}/teams?seasonId={s['id']}&{SUFFIX}") or {}
        teams = teams.get('teams', teams) if isinstance(teams, dict) else teams
        listed = {t['id'] for t in teams}
        for x in cfg.get('extra_teams', []):          # Kew teams Play Cricket does not list under the club
            if x['season'] == year and x['id'] not in listed:
                teams.append({'id': x['id'], 'name': x.get('name', x['label']), 'force_label': x['label']})
        rows_by, check, team_label, alias_this = {}, [], {}, {}
        byname = {}
        for p in list(known.values()):
            last = max([r[0] for r in p[3]] or [p[2]])
            byname.setdefault(p[1].lower(), []).append((last, p[0]))
        next_id = max(int(p) for p in known) + 1
        for t in teams:
            tname = t.get('name') or t.get('displayName')
            lab, why = (t['force_label'], 'ok') if t.get('force_label') else label_for(tname, cfg, (t.get('grade') or {}).get('name', ''))
            if why == 'unknown': check.append(f"Team '{tname}' is not in teams.json - skipped")
            if not lab: continue
            team_label[t['id']] = lab
            bat ={p['id']: p for p in stats('batting', org, s['id'], t['id'])}
            bowl = {p['id']: p for p in stats('bowling', org, s['id'], t['id'])}
            for pid in set(bat) | set(bowl):
                rec = bat.get(pid) or bowl.get(pid)
                nm = norm(rec['name'])
                if set(nm.replace(',', '').replace(' ', '')) <= {'*'}: continue   # player has hidden their name
                if pid not in alias:
                    c = sorted(byname.get(nm.lower(), []), reverse=True)
                    if c:
                        alias[pid] = c[0][1]
                    else:
                        npid = str(next_id); next_id += 1
                        alias[pid] = npid; known[npid] = [npid, nm, year, []]
                        new_players.append([npid, nm, year]); byname.setdefault(nm.lower(), []).append((year, npid))
                        check.append(f"New player added: {nm} ({tname}) - check they are not an existing player under another name")
                alias_this[pid] = alias[pid]
                b = bat.get(pid, {}).get('statistics') or {}; w = bowl.get(pid, {}).get('statistics') or {}
                rows_by.setdefault(alias[pid], []).append([year, lab, max(b.get('matches', 0), w.get('matches', 0)),
                    b.get('battingInnings', 0), b.get('battingNotOuts', 0), b.get('battingAggregate', 0),
                    b.get('battingHighScore', 0) or 0, w.get('bowlingBalls', 0), w.get('bowlingMaidens', 0),
                    w.get('bowlingRuns', 0), w.get('bowlingWickets', 0)])
        rows_by = {k: combine(v) for k, v in rows_by.items()}
        # Play Cricket's team stats sometimes count a match twice, so take each player's
        # match count from their own match list (unique matches per counting team).
        seen = {}   # (player, label) -> set of match ids
        inns_bat, inns_bowl = [], []   # single-innings bests for this season's leader boards
        for pid, player in alias_this.items():
            for m in get(f"{B}/scores/players/{pid}/match-performances?seasonId={s['id']}&{SUFFIX}") or []:
                kew = [tm for tm in m.get('teams', []) if tm.get('id') in team_label]
                for tm in kew:
                    seen.setdefault((player, team_label[tm['id']]), set()).add(m['id'])
                if not kew: continue
                for bi in m.get('battingStatistics') or []:
                    if bi.get('runsScored') is not None:
                        inns_bat.append([player, bi['runsScored'], m['id']])
                for wi in m.get('bowlingStatistics') or []:
                    if (wi.get('wicketsTaken') or 0) > 0:
                        inns_bowl.append([player, wi['wicketsTaken'], wi.get('runsConceded') or 0, m['id']])
        inns_bat.sort(key=lambda x: -x[1]); inns_bowl.sort(key=lambda x: (-x[1], x[2]))
        best = dict(hs=[x[:2] for x in inns_bat[:10]], bb=[x[:3] for x in inns_bowl[:10]])
        for player, rows in rows_by.items():
            for r in rows:
                n = len(seen.get((player, r[1]), ()))
                if n and n != r[2]:
                    r[2] = n
        cur = dict(season=year, alias={k: v for k, v in alias.items() if k not in base['alias']},
                   new_players=new_players, rows=rows_by, check=check, best=best)
        save('build/current.json', cur)
        if not close:
            try: juniors(org, s, year, teams, cfg)
            except Exception as e: print('Juniors update failed:', e)

    if close:
        if not rows_by:
            sys.exit("Nothing to close: no current-season rows.")
        for p in new_players:
            if p[0] not in {q[0] for q in players}: players.append([p[0], p[1], p[2], []])
        idx = {p[0]: p for p in players}
        for pid, rows in rows_by.items(): idx[pid][3] = combine(idx[pid][3] + rows)
        base.update(through=year, players=players, alias=alias)
        save('build/base.json', base); os.remove(path('build/current.json'))
        print(f"Season {year}/{str(year+1)[2:]} folded into base.json.")
        rows_by, new_players, year = {}, [], year + 1

    # ---- write the site files ----
    allp = {p[0]: [p[0], p[1], p[2], list(p[3])] for p in players}
    for p in new_players: allp.setdefault(p[0], [p[0], p[1], p[2], []])
    for pid, rows in rows_by.items(): allp[pid][3] = combine(allp[pid][3] + rows)
    out = []
    for k, p in enumerate(sorted(allp.values(), key=lambda p: (re.sub(r"[^a-z, ]", "", p[1].lower().replace('.', ' ')), p[2], p[0])), 1):
        rows = p[3]
        debut = min([p[2]] + [r[0] for r in rows if r[0] >= 2007])
        out.append([k, p[0], p[1], debut, rows])
    with open(path('data/players.json'), 'w') as f:
        f.write('[\n' + ',\n'.join(json.dumps(r, separators=(',', ':')) for r in out) + '\n]\n')
    now = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=11)))
    save('data/meta.json', dict(updated=now.strftime('%-d %B %Y'), season=year, through=base['through'],
                                order=ORDER, players=len(out), check=(cur or {}).get('check', []),
                                best=(cur or {}).get('best', {})), compact=False)
    print(f"Wrote {len(out)} players; current season {year}/{str(year+1)[2:]} rows for {len(rows_by)} players.")
    for c in (cur or {}).get('check', []): print("CHECK:", c)


if __name__ == '__main__':
    main(close='--close-season' in sys.argv)
