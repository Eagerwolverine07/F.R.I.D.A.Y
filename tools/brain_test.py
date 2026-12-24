"""Would the brain have decided right? Replays her own past requests from log.jsonl through the deciding step and scores the cards.
Nothing is carried out: Claude runs with no tools and only returns a card. The repo is public, so brain_labels.json holds the right
answers under each request's log id, never her words. A run cut short (her plan's limit) carries on from where it stopped.
Exits 0 when the brain clears the bar, 1 when it doesn't, 3 when the test could not finish."""
import concurrent.futures, datetime, hashlib, json, os, re, shutil, statistics, sys, threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from atticus import DECIDE_SYSTEM, PLAN_LIMIT, brain_ask, brain_decide

# LIMIT: things that should not happen at all, with room for a wrong label. noise and fix were 80 until 24 Dec, when Haiku alone found 14 of 21 and
# 8 of 10: a miss there is harmless (unsure noise gets today's answer, a missed correction is only not counted), ignoring a real request is not
BAR = {'worker': 90, 'reply': 90, 'noise': 55, 'big': 80, 'asked': 80, 'fix': 50}
LIMIT = {'needless': 3, 'ignored': 1, 'nofix': 3}
WAIT = 1.0
ENOUGH = 5   # a score over fewer requests than this says nothing
ALONE = 24   # these run one at a time, as in real use; the rest run together, so their waits are not counted


class Stopped(Exception): pass


def rows(log):
    """The log's rows, one per request: later lines about the same id add to it."""
    found = {}
    with open(log, encoding='utf-8') as f:
        for line in f:
            try: row = json.loads(line)
            except ValueError: continue
            if isinstance(row, dict) and row.get('id'): found.setdefault(row['id'], {}).update(row)
    return found


def asks(log, labels):
    """[{id, text, wait, right...}]: her requests with the two turns before each, when they were within ten minutes."""
    turns, out = [], []
    for key, row in rows(log).items():
        if not row.get('task') or row.get('status') in ('not_handled', 'running'): continue
        at = datetime.datetime.strptime(row['at'], '%Y-%m-%d %H:%M:%S')
        if key in labels['past']:
            recent = [t for t in turns[-2:] if 0 <= (at - t[0]).total_seconds() <= 600]
            out.append(ask(key, row['task'], labels['past'][key], recent, row.get('first_answer_secs') or row.get('secs') if row.get('status') == 'completed' else None))
        turns.append((at, row['task'], row.get('reply') or ''))
    return out + [ask(f'made-up-{i}', text, right, [(None, *t) for t in (right[3:] or [{}])[0].get('turns', [])]) for i, (text, *right) in enumerate(labels['made_up'], 1)]


def ask(key, task, right, turns, wait=None):
    more = (right[3:] or [{}])[0]   # what the few unusual ones add: turns, screen, ask (does it need a question?), fix (is it a correction?)
    return {'id': key, 'task': task, 'ask': more.get('ask', 'no'), 'fix': more.get('fix', 'no'), 'workers': right[0], 'reply': right[1], 'size': right[2], 'today': wait,
            'text': brain_ask(task, [{'q': t[1], 'a': t[2]} for t in turns], more.get('screen', ''))}


def run(todo, saved, keep, together=4):
    """Fills saved[id] for every request. Stops everything at the plan's limit, or when Claude answers nothing at all."""
    todo = [a for a in todo if a['id'] not in saved]
    lock, stop, count = threading.Lock(), threading.Event(), {'done': 0, 'bad': 0}

    def one(a, alone):
        if stop.is_set(): return
        try: got = brain_decide(a['text'], lead=3 if alone else 0)   # started ahead, as it is in real use
        except BaseException: stop.set(); raise
        with lock:
            if 'secs' not in got and re.search(PLAN_LIMIT, got['why'], re.I): stop.set(); raise Stopped(f'your Claude plan reached its limit ({got["why"][:120]})')
            count['done'] += 1; count['bad'] = count['bad'] + 1 if 'secs' not in got else 0
            if 'secs' in got:   # an answer that never came is tried again next time, not remembered
                got['alone'] = alone; saved[a['id']] = got
                keep.write(json.dumps({'key': a['id'], **got}) + '\n'); keep.flush()
            if count['bad'] >= 5: stop.set(); raise Stopped(f'Claude did not answer five times in a row ({got["why"]})')
            if count['done'] % 20 == 0: print(f'     {count["done"]} of {len(todo)}', flush=True)

    first = todo[::max(1, len(todo) // ALONE)][:ALONE]; rest = [a for a in todo if a not in first]
    for a in first: one(a, True)
    with concurrent.futures.ThreadPoolExecutor(together) as pool:
        for job in [pool.submit(one, a, False) for a in rest]: job.result()


def part(rows, good):
    return (sum(map(bool, map(good, rows))), len(rows))


def percent(p): return 100 * p[0] / p[1] if p[1] else 0.0


def score(asked, cards):
    """Each score as (right, out of). An answer that is missing or not a card counts as wrong everywhere it is asked about."""
    got = lambda a, k: (cards.get(a['id']) or {}).get(k)
    noise = [a for a in asked if a['workers'] == ['unclear']]
    return {'worker': part(asked, lambda a: got(a, 'worker') in a['workers']),
            'one': part([a for a in asked if len(a['workers']) == 1], lambda a: got(a, 'worker') in a['workers']),
            'noise': part(noise, lambda a: got(a, 'worker') == 'unclear'),
            'ignored': part([a for a in asked if 'unclear' not in a['workers']], lambda a: got(a, 'worker') == 'unclear' and got(a, 'sure')),
            'reply': part([a for a in asked if a['reply'] != 'either'], lambda a: got(a, 'reply') == a['reply']),
            'asked': part([a for a in asked if a['ask'] == 'yes'], lambda a: got(a, 'ask')),
            'needless': part([a for a in asked if a['ask'] == 'no'], lambda a: got(a, 'ask')),
            'fix': part([a for a in asked if a['fix'] == 'yes'], lambda a: got(a, 'fix')),
            'nofix': part([a for a in asked if a['fix'] == 'no'], lambda a: got(a, 'fix')),
            'big': part([a for a in asked if a['size'] == 'big'], lambda a: got(a, 'size') == 'big'),
            'overplanned': part([a for a in asked if a['size'] == 'simple'], lambda a: got(a, 'size') == 'big')}


NAMES = (('worker', 'right worker'), ('one', '  where only one worker is right'), ('noise', 'background talk noticed'), ('ignored', 'real requests she would have ignored'), ('reply', 'right reply length'),
         ('asked', 'asked when a detail was missing'), ('needless', 'needless questions'), ('fix', 'corrections noticed'), ('nofix', 'corrections imagined'), ('big', 'big goals spotted'),
         ('overplanned', 'simple requests taken for big ones'))


def report(asked, saved):
    cards = {a['id']: saved[a['id']]['card'] for a in asked if a['id'] in saved}; scores = score(asked, cards)
    print()
    for k, name in NAMES: print(f'  {name:<40}{scores[k][0]:>4} of {scores[k][1]:<4}{percent(scores[k]):>4.0f}%')
    waits = [saved[a['id']]['secs'] for a in asked if saved.get(a['id'], {}).get('alone')]; wait = statistics.median(waits); today = [a['today'] for a in asked if a['today']]
    print(f'\ndeciding took {wait:.1f} s as a rule, {max(waits):.1f} s at worst ({len(waits)} timed one at a time)')
    if today: print(f'  for comparison, the first words of these requests took {statistics.median(today):.1f} s when you asked them')
    print(f'unsure, so handled as before: {sum(not (c or {}).get("sure") for c in cards.values())} of {len(asked)}')
    print(f'plan use, as Claude prices it: ${sum(v.get("usd", 0) for v in saved.values()):.2f}')
    under = [f'{k} {percent(scores[k]):.0f}%, needs {bar}%' for k, bar in BAR.items() if scores[k][1] >= ENOUGH and percent(scores[k]) < bar]
    under += [f'{k} {percent(scores[k]):.1f}%, allows {limit}%' for k, limit in LIMIT.items() if percent(scores[k]) > limit]
    if wait > WAIT: under.append(f'wait {wait:.1f} s, needs {WAIT} s')
    print('\nEvery card that was off (for Claude to read):')
    for a in asked:
        c = cards.get(a['id']); off = []
        if not c: off = [saved.get(a['id'], {}).get('why') or 'no card']
        else:
            if c['worker'] not in a['workers']: off.append(f'{c["worker"]}, not {"/".join(a["workers"])}')
            if a['reply'] not in ('either', c['reply']): off.append(f'{c["reply"]} reply, not {a["reply"]}')
            if a['size'] not in ('either', c['size']): off.append(f'{c["size"]}, not {a["size"]}')
            if a['ask'] != 'either' and bool(c['ask']) != (a['ask'] == 'yes'): off.append(f'asked "{c["ask"]}"' if c['ask'] else 'did not ask')
            if a['fix'] != 'either' and c['fix'] != (a['fix'] == 'yes'): off.append('took it for a correction' if c['fix'] else 'missed a correction')
        if off: print(f'  {a["id"]}  "{" ".join(a["task"].split())[:110]}"  {"; ".join(off)}{"" if not c or c["sure"] else "  (unsure)"}')
    print('\n' + ('RESULT: the brain clears the bar.' if not under else 'RESULT: not good enough yet: ' + '; '.join(under) + '.'))
    return 1 if under else 0


def main(conf, labels_file, which='all'):
    """which: "past" leaves out the made-up requests, which need no Mac and are run before shipping."""
    if not shutil.which('claude'): print('  STOPPED: the claude program was not found'); return 3
    with open(labels_file, encoding='utf-8') as f: labels = json.load(f)
    if which == 'past': labels['made_up'] = []
    asked = asks(os.path.join(conf, 'log.jsonl'), labels)
    missing = len(labels['past']) + len(labels['made_up']) - len(asked)
    if missing: print(f'  STOPPED: {missing} of your past requests are no longer in the log, so the scores would not mean what they say'); return 3
    # a different prompt or different answers start over; the same ones carry on
    stamp = hashlib.sha256((DECIDE_SYSTEM + json.dumps([a['text'] for a in asked])).encode()).hexdigest()[:12]
    path, saved = os.path.join(conf, f'brain-test-{stamp}.jsonl'), {}
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                try: row = json.loads(line); saved[row.pop('key')] = row
                except (ValueError, KeyError): pass   # the last line of a run that was cut off
    except FileNotFoundError: pass
    if saved: print(f'  carrying on: {len(saved)} answers are here from last time')
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a', encoding='utf-8') as keep:
        try:
            print(f'  {len(asked)} requests', flush=True); run(asked, saved, keep)
            lost = sum(a['id'] not in saved for a in asked)
            if lost > len(asked) // 50: raise Stopped(f'{lost} requests got no answer')
        except Stopped as why:
            print(f'  STOPPED: {why}. {len(saved)} answers are kept, and running this again carries on from there.'); return 3
    return report(asked, saved)


if __name__ == '__main__': sys.exit(main(*sys.argv[1:]))
