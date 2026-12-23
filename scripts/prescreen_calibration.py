"""Calibrates the Jev pre-screen against the stored generative reads. Run from a copy of the data folder with Jev allowed
in its llm-settings.json and a key set; it calls Jev once per stored read and writes nothing but the results file.
    python scripts/prescreen_calibration.py results.json         screen and report
    python scripts/prescreen_calibration.py results.json --again report on saved results without calling Jev"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'backend'))
import judge
import llm


def screen():
    jobs = {job['id']: job for job in json.loads(Path('openings.json').read_text())['jobs']}
    reads = {key: read for key, read in judge.load().items() if not read.get('failed') and key in jobs}
    person = judge.candidate_state()

    def one(key):
        found = llm.decide(dict(person, **judge.screen_state(jobs[key])), judge.questions(), 'prescreen', capped=False)
        return dict(id=key, read=reads[key]['fit'], readHandsOn=reads[key]['handsOn'], readSeniority=reads[key]['seniority'],
                    screen=judge.screened(found['answers']), ms=found['ms'], input=found['usage']['input'], cost=found['cost'],
                    model=found['model'])

    with ThreadPoolExecutor(judge.config['screen']['workers']) as workers:
        return list(workers.map(one, reads))


def report(rows):
    fits = judge.fits
    print(f'{len(rows)} stored reads screened by {rows[0]["model"]}\n\nread \\ Jev  ' + ''.join(f'{fit:>9}' for fit in fits))
    for read in reversed(fits):
        print(f'{read:<11}' + ''.join(f'{sum(row["read"] == read and row["screen"]["fit"] == fit for row in rows):>9}' for fit in fits))
    print(f"\nexact {sum(row['read'] == row['screen']['fit'] for row in rows) / len(rows):.0%}, within one level "
          f"{sum(abs(fits.index(row['read']) - fits.index(row['screen']['fit'])) <= 1 for row in rows) / len(rows):.0%}, "
          f"hands-on agrees {sum(row['readHandsOn'] == (row['screen']['handsOn'] >= 0.5) for row in rows) / len(rows):.0%}, "
          f"seniority agrees {sum(row['readSeniority'] == row['screen']['seniority'] for row in rows) / len(rows):.0%}")
    print('\nskip at P(poor) >=   skipped   read poor   read stretch   read good or strong   precision')
    for threshold in (0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95):
        skipped = [row['read'] for row in rows if row['screen']['poor'] >= threshold]
        counts = [skipped.count('poor'), skipped.count('stretch'), skipped.count('good') + skipped.count('strong')]
        print(f'{threshold:>19}{len(skipped):>10}{counts[0]:>12}{counts[1]:>15}{counts[2]:>22}'
              f'{counts[0] / len(skipped) if skipped else 0:>12.0%}')
    skipped = [row['read'] for row in rows if judge.skips(row['screen'])]
    print(f"\nconfigured rule {judge.config['screen']['skip']}: skips {len(skipped)}, read as " +
          ', '.join(f'{fit} {skipped.count(fit)}' for fit in fits if fit in skipped))
    times, tokens = sorted(row['ms'] for row in rows), [row['input'] for row in rows]
    print(f"\nlatency median {median(times)} ms, p95 {times[int(0.95 * (len(times) - 1))]} ms; input tokens median {median(tokens)}; "
          f"cost per 1,000 roles ${1000 * sum(row['cost'] for row in rows) / len(rows):.3f}")


if __name__ == '__main__':
    target = Path(sys.argv[1])
    if '--again' not in sys.argv:
        target.write_text(json.dumps(screen(), indent=1))
    report(json.loads(target.read_text()))
