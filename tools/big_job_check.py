"""Do big jobs work with the Claude on this Mac? One small made-up goal for real: the lead must send two helpers out and come back with an
answer. Nothing of hers is read or changed: it works in a folder of its own. Exits 0 when it worked, 1 otherwise."""
import json, os, sys, tempfile, time

GOAL = 'Find the year Box (box.com) was founded and the year Dropbox was founded. Send one helper for each, both at the same time, then tell me which is older.'


def main(limit=110):
    with tempfile.TemporaryDirectory() as folder:
        os.environ['ATTICUS_DIR'] = folder
        for name in ('ATTICUS_ASK', 'ATTICUS_AGENT', 'ATTICUS_UI'): os.environ.pop(name, None)
        with open(os.path.join(folder, 'settings.json'), 'w') as f: json.dump({'agentUserTools': False}, f)
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import atticus
        manager = atticus.Agents(emit=lambda event: None)
        try:
            row = manager.prepare({'title': 'Check', 'brief': GOAL, 'request': GOAL, 'context': '', 'big': True, 'accepted': True}); manager.start(row['id'])
            start = time.monotonic()
            while row['status'] in ('offered', 'queued', 'running') and time.monotonic() - start < limit: manager.tick(); time.sleep(.2)
            with open(os.path.join(row['directory'], 'log.jsonl'), encoding='utf-8') as f: events = [json.loads(line).get('data') or {} for line in f]
            helpers = {b['id'] for e in events if e.get('type') == 'assistant' for b in atticus.message_blocks(e) if b.get('type') == 'tool_use' and b.get('name') == 'Agent'}
            worked = {b.get('tool_use_id') for e in events if e.get('type') == 'user' for b in atticus.message_blocks(e) if b.get('type') == 'tool_result' and not b.get('is_error')}
            good = row['status'] == 'done' and len(helpers & worked) >= 2 and '2005' in row.get('result', '') + row.get('summary', '')
            print(f'  {len(helpers & worked)} of {len(helpers)} helpers came back, {row["status"]} after {time.monotonic() - start:.0f} s: ' + ' '.join(str(row.get('summary') or row.get('step') or 'no answer').split())[:200])
            return 0 if good else 1
        finally: manager.close()


if __name__ == '__main__': sys.exit(main())
