"""Would the brain have decided right? Replays her own past requests from log.jsonl through the deciding step and scores the cards.
Nothing is carried out: Claude runs with no tools and only returns a card. The repo is public, so brain_labels.json holds the right
answers under each request's log id, never her words. A run cut short (her plan's limit) carries on from where it stopped.
Exits 0 when the brain clears the bar, 1 when it doesn't, 3 when the test could not finish."""
import concurrent.futures, datetime, hashlib, json, os, re, shutil, statistics, sys, threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from atticus import DECIDE_SYSTEM, PLAN_LIMIT, brain_ask, brain_decide

BAR = {'worker': 90, 'reply': 90, 'noise': 80, 'big': 80, 'wait': 1.0}   # set before the first run, so the scores can't move it
ALONE = 24   # these run one at a time, as in real use; the rest run together, so their waits are not counted
SECOND = 60   # the most unsure cards that go on to the bigger model, to protect her plan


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


def run(todo, model, saved, keep, together=3):
    """Fills saved[model:id] for every request. Stops everything at the plan's limit, or when Claude answers nothing at all."""
    todo = [a for a in todo if f'{model}:{a["id"]}' not in saved]
    if not todo: return
    lock, stop, count = threading.Lock(), threading.Event(), {'done': 0, 'bad': 0}

    def one(a, alone):
        if stop.is_set(): return
        try: got = brain_decide(a['text'], model, lead=3)   # started ahead, as it will be in real use
        except BaseException: stop.set(); raise
        with lock:
            if 'secs' not in got and re.search(PLAN_LIMIT, got['why'], re.I): stop.set(); raise Stopped(f'your Claude plan reached its limit ({got["why"][:120]})')
            count['done'] += 1; count['bad'] = count['bad'] + 1 if 'secs' not in got else 0
            if 'secs' in got:   # an answer that never came is tried again next time, not remembered
                got['alone'] = alone; saved[f'{model}:{a["id"]}'] = got
                keep.write(json.dumps({'key': f'{model}:{a["id"]}', **got}) + '\n'); keep.flush()
            if count['bad'] >= 5: stop.set(); raise Stopped(f'Claude did not answer five times in a row ({got["why"]})')
            if count['done'] % 20 == 0: print(f'     {count["done"]} of {len(todo)}', flush=True)

    step = max(1, len(todo) // ALONE); first = todo[::step][:ALONE]; rest = [a for a in todo if a not in first]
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
            'deaf': part([a for a in asked if 'unclear' not in a['workers']], lambda a: got(a, 'worker') == 'unclear'),
            'reply': part([a for a in asked if a['reply'] != 'either'], lambda a: got(a, 'reply') == a['reply']),
            'asked': part([a for a in asked if a['ask'] == 'yes'], lambda a: got(a, 'ask')),
            'needless': part([a for a in asked if a['ask'] == 'no'], lambda a: got(a, 'ask')),
            'fix': part([a for a in asked if a['fix'] == 'yes'], lambda a: got(a, 'fix')),
            'nofix': part([a for a in asked if a['fix'] == 'no'], lambda a: got(a, 'fix')),
            'big': part([a for a in asked if a['size'] == 'big'], lambda a: got(a, 'size') == 'big'),
            'overplanned': part([a for a in asked if a['size'] == 'simple'], lambda a: got(a, 'size') == 'big')}


def report(asked, saved, small, large):
    first = {a['id']: saved[f'{small}:{a["id"]}'] for a in asked if f'{small}:{a["id"]}' in saved}
    second = {a['id']: saved[f'{large}:{a["id"]}'] for a in asked if f'{large}:{a["id"]}' in saved}
    cards = {k: v['card'] for k, v in first.items()}; both = {**cards, **{k: v['card'] for k, v in second.items() if v['card']}}
    alone, final = score(asked, cards), score(asked, both)
    line = lambda name, s: f'  {name:<46}{s[0]:>4} of {s[1]:<4}{percent(s):>4.0f}%'
    for title, s in ((f'{small} alone', alone), (f'{small}, with {large} for the unsure ones', final)):
        print(f'\n{title}:')
        for name, k in (('right worker', 'worker'), ('  where only one worker is right', 'one'), ('noise left alone', 'noise'), ('real requests mistaken for noise', 'deaf'),
                        ('right reply length', 'reply'), ('big goals spotted', 'big'), ('simple requests planned for nothing', 'overplanned')): print(line(name, s[k]))
    waits = [v['secs'] for v in first.values() if v['alone']]; more = [v['secs'] for v in second.values() if v['alone']]
    today = [a['today'] for a in asked if a['today']]
    print(f'\nwait added by the deciding step: usually {statistics.median(waits):.1f} s, at worst {max(waits):.1f} s ({len(waits)} timed one at a time)')
    if more: print(f'  when {large} has to help: {statistics.median(more):.1f} s more, for {len(second)} of {len(asked)} requests')
    if today: print(f'  for comparison, the first words of these requests took {statistics.median(today):.1f} s when you asked them')
    print('plan use, as Claude prices it: ' + ', '.join(f'{len(d)} on {next(iter(d.values()))["model"]} ${sum(v["usd"] for v in d.values()):.2f}' for d in (first, second) if d))
    checks = {'worker': percent(final['worker']), 'reply': percent(final['reply']), 'noise': percent(final['noise']), 'big': percent(final['big'])}
    under = [f'{k} {v:.0f}%, needs {BAR[k]}%' for k, v in checks.items() if v < BAR[k]]
    if statistics.median(waits) > BAR['wait']: under.append(f'wait {statistics.median(waits):.1f} s, needs {BAR["wait"]} s')
    print('\nEvery card that was off (for Claude to read):')
    for a in asked:
        c = both.get(a['id']); off = []
        if not c: off = [first.get(a['id'], {}).get('why') or 'no card']
        else:
            if c['worker'] not in a['workers']: off.append(f'{c["worker"]}, not {"/".join(a["workers"])}')
            if a['reply'] not in ('either', c['reply']): off.append(f'{c["reply"]} reply, not {a["reply"]}')
            if a['size'] not in ('either', c['size']): off.append(f'{c["size"]}, not {a["size"]}')
        if off: print(f'  {a["id"]}  "{" ".join(a["task"].split())[:110]}"  {"; ".join(off)}{"" if not c or c["sure"] else "  (unsure)"}')
    print('\n' + ('RESULT: the brain clears the bar.' if not under else 'RESULT: not good enough yet: ' + '; '.join(under) + '.'))
    return 1 if under else 0


def main(conf, labels_file, small='haiku', large='sonnet'):
    if not shutil.which('claude'): print('  STOPPED: the claude program was not found'); return 3
    with open(labels_file, encoding='utf-8') as f: labels = json.load(f)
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
            print(f'  {len(asked)} requests, first with {small}', flush=True); run(asked, small, saved, keep)
            lost = [a for a in asked if f'{small}:{a["id"]}' not in saved]
            if len(lost) > len(asked) // 50: raise Stopped(f'{len(lost)} requests got no answer')
            unsure = [a for a in asked if a not in lost and not (saved[f'{small}:{a["id"]}']['card'] or {}).get('sure')][:SECOND]
            print(f'  {len(unsure)} it was unsure about, now with {large}', flush=True); run(unsure, large, saved, keep)
        except Stopped as why:
            print(f'  STOPPED: {why}. {len(saved)} answers are kept, and running this again carries on from there.'); return 3
    return report(asked, saved, small, large)


if __name__ == '__main__': sys.exit(main(*sys.argv[1:]))
