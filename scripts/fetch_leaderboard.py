"""Fetch per-task leaderboard trial stats from the public DeepSWE v1.1 task pages, once, politely.

Usage: python3 scripts/fetch_leaderboard.py tasks.json leaderboard.json
Reads task ids from tasks.json, fetches https://deepswe.datacurve.ai/data/v1.1/tasks/<id> with a few seconds
between requests, and writes a compact summary per task (trial count, passes, median steps and peak context,
per-model pass counts). Re-running skips tasks already in the output file.
"""
import json, re, statistics, sys, time, urllib.request

URL = "https://deepswe.datacurve.ai/data/v1.1/tasks/{}"
UA = "Mozilla/5.0 (compatible; benchmark-results-page/1.0)"
FIELDS = {
    "model": r'model:"([^"]*)"', "effort": r'reasoning_effort:"([^"]*)"', "harness": r'harness:"([^"]*)"',
    "passed": r"passed:!([01])", "included": r"included_in_score:!([01])",
    "steps": r"n_agent_steps:(\d+)", "peak": r"peak_context_tokens:(\d+)",
}


def parse(html, task):
    m = re.search(r"<span>Trials</span><span[^>]*>(\d+)/(\d+)</span>", html)
    trials = []
    for chunk in html.split('trial_name:"')[1:]:
        if f'task_name:"{task}"' not in chunk[:300]:
            continue
        rec = {}
        for k, rx in FIELDS.items():
            f = re.search(rx, chunk[:2500])
            rec[k] = f.group(1) if f else None
        trials.append(rec)
    scored = [t for t in trials if t["included"] == "0"]  # JS minified: !0 is true
    steps = [int(t["steps"]) for t in scored if t["steps"]]
    peaks = [int(t["peak"]) for t in scored if t["peak"]]
    models = {}
    for t in scored:
        key = f'{t["model"]} {t["effort"] or ""}'.strip()
        a = models.setdefault(key, [0, 0, []])
        a[0] += t["passed"] == "0"  # '!0' is JS true
        a[1] += 1
        if t["steps"]:
            a[2].append(int(t["steps"]))
    return {
        "passed": int(m.group(1)) if m else sum(t["passed"] == "0" for t in scored),
        "trials": int(m.group(2)) if m else len(scored),
        "median_steps": statistics.median(steps) if steps else None,
        "median_peak": statistics.median(peaks) if peaks else None,
        "models": {k: [v[0], v[1], round(statistics.mean(v[2]), 1) if v[2] else None] for k, v in sorted(models.items())},
    }


def main():
    tasks = [t["id"] for t in json.load(open(sys.argv[1]))["tasks"]]
    out_path = sys.argv[2]
    try:
        out = json.load(open(out_path))
    except FileNotFoundError:
        out = {"source": "https://deepswe.datacurve.ai/data/v1.1/tasks/", "fetched": None, "tasks": {}}
    for i, task in enumerate(tasks):
        if task in out["tasks"]:
            continue
        req = urllib.request.Request(URL.format(task), headers={"User-Agent": UA})
        try:
            html = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
            out["tasks"][task] = parse(html, task)
            print(i, task, out["tasks"][task]["passed"], "/", out["tasks"][task]["trials"], flush=True)
        except Exception as e:  # keep going; a re-run picks up the gaps
            print(i, task, "ERROR", e, flush=True)
        out["fetched"] = time.strftime("%Y-%m-%d")
        json.dump(out, open(out_path, "w"), indent=1)
        time.sleep(4)


if __name__ == "__main__":
    main()
