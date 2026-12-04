"""Collect a public snapshot of the DeepSWE run. Runs on the inference box, read-only, cwd = the run directory.

Reads the job list from publish-jobs.txt, finished-trial stats from scratch/analyze.py (which caches its own
stats.json per trial), in-progress trials from their growing trajectory files, and the 15 s sampler log.
Prints one JSON document on stdout. Writes nothing except what analyze.py caches.
Only aggregate numbers leave this script: no task instructions, trajectories, patches or paths.
"""
import datetime as dt, glob, json, os, subprocess, sys, time

TARGET_POINTS = 720  # sampler buckets kept for the chart


def epoch(s, naive_is_local=False):
    if not s:
        return None
    d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.astimezone() if naive_is_local else d.replace(tzinfo=dt.timezone.utc)
    return round(d.timestamp())


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return None


def job_info(name):
    d = f"jobs/{name}"
    r = load(f"{d}/result.json") or {}
    c = load(f"{d}/config.json") or {}
    st = r.get("stats") or {}
    return {
        "name": name,
        "started": epoch(r.get("started_at"), naive_is_local=True),
        "finished": epoch(r.get("finished_at"), naive_is_local=True),
        "updated": epoch(r.get("updated_at"), naive_is_local=True),
        "total": r.get("n_total_trials"),
        "completed": st.get("n_completed_trials"),
        "errored": st.get("n_errored_trials"),
        "running": st.get("n_running_trials"),
        "pending": st.get("n_pending_trials"),
        "concurrency": c.get("n_concurrent_trials"),
    }


def running_trials(name):
    out = []
    for d in sorted(glob.glob(f"jobs/{name}/*__*/")):
        d = d.rstrip("/")
        r = load(d + "/result.json")
        if r and r.get("finished_at"):
            continue
        cfg = load(d + "/config.json") or {}
        task = os.path.basename((cfg.get("task") or {}).get("path", "")) or os.path.basename(d).split("__")[0]
        tp = d + "/agent/mini-swe-agent.trajectory.json"
        row = {"job": name, "task": task, "started": round(os.path.getmtime(d + "/config.json")),
               "phase": "setting up", "steps": 0, "think_steps": 0, "peak_prompt": 0, "out_tokens": 0, "last_step": None}
        t = load(tp) if os.path.exists(tp) else None
        if t:
            row["phase"] = "grading" if (t.get("info") or {}).get("exit_status") else "agent working"
            for m in t.get("messages", []):
                if m.get("role") != "assistant":
                    continue
                ex = m.get("extra") or {}
                u = (ex.get("response") or {}).get("usage") or {}
                row["steps"] += 1
                row["peak_prompt"] = max(row["peak_prompt"], u.get("prompt_tokens") or 0)
                row["out_tokens"] += u.get("completion_tokens") or 0
                if m.get("reasoning_content"):
                    row["think_steps"] += 1
                if ex.get("timestamp"):
                    row["last_step"] = round(ex["timestamp"])
        elif os.path.exists(d + "/agent") and os.listdir(d + "/agent"):
            row["phase"] = "agent starting"
        out.append(row)
    return out


def sampler(since):
    states, reqs = [], []
    try:
        f = open("logs/sampler.jsonl")
    except FileNotFoundError:
        return None, None
    with f:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("t", 0) < since:
                continue
            if "req" in x:
                r = x["req"]
                reqs.append((round(r.get("time") or x["t"]), r.get("decode_tok_s"), r.get("output_tokens") or 0,
                             r.get("prompt_tokens") or 0, r.get("hit_rate")))
            elif "state" in x:
                states.append(x)
    if not states:
        return None, None
    t0, t1 = states[0]["t"], states[-1]["t"]
    bucket = max(60, -(-(t1 - t0) // TARGET_POINTS))
    bucket = -(-bucket // 60) * 60
    rows = {}
    for s in states:
        b = rows.setdefault((s["t"] - t0) // bucket, {"n": 0, "gen": [], "act": 0, "q": 0, "load": [], "mem": None, "pre": None})
        b["n"] += 1
        if s.get("state") == "generating" and s.get("tok_s"):
            b["gen"].append(s["tok_s"])
        b["act"] = max(b["act"], s.get("active") or 0)
        b["q"] = max(b["q"], s.get("queued") or 0)
        if s.get("load1") is not None:
            b["load"].append(s["load1"])
        if s.get("memavail_gb") is not None:
            b["mem"] = s["memavail_gb"] if b["mem"] is None else min(b["mem"], s["memavail_gb"])
        if s.get("preemptions") is not None:
            b["pre"] = s["preemptions"]
    rq = {}
    for t, dec, out_tok, p, hr in reqs:
        b = rq.setdefault((t - t0) // bucket, {"dec": [], "out": 0, "n": 0})
        if dec:
            b["dec"].append(dec)
        b["out"] += out_tok
        b["n"] += 1
    mean = lambda v, nd=1: round(sum(v) / len(v), nd) if v else None
    series = []
    for k in sorted(set(rows) | set(rq)):
        b = rows.get(k, {"n": 0, "gen": [], "act": 0, "q": 0, "load": [], "mem": None, "pre": None})
        r = rq.get(k, {"dec": [], "out": 0, "n": 0})
        series.append([t0 + k * bucket, mean(b["gen"]), round(len(b["gen"]) / b["n"], 2) if b["n"] else None,
                       b["act"], b["q"], mean(b["load"], 2), b["mem"], b["pre"], mean(r["dec"]), r["out"], r["n"]])
    last = states[-1]
    live = {k: last.get(k) for k in ("t", "state", "tok_s", "phase", "active", "queued", "load1", "memavail_gb", "preemptions")}
    recent = [r for r in reqs if r[0] >= t1 - 600 and r[1]]
    live["decode_10min"] = mean([r[1] for r in recent])
    live["requests_total"] = len(reqs)
    live["output_tokens_total"] = sum(r[2] for r in reqs)
    return {"bucket_s": bucket,
            "cols": ["t", "tok_s", "busy", "active_max", "queued_max", "load1", "memavail_gb", "preemptions",
                     "req_decode_tok_s", "req_out_tokens", "requests"],
            "rows": series}, live


def basalt_build():
    """Commit of the Basalt checkout the running server was started from (its working directory). No paths leave."""
    try:
        pid = open("basalt-deepswe.pid").read().strip()
        cwd = os.readlink(f"/proc/{pid}/cwd")
        g = lambda *a: subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, timeout=20).stdout.strip() or None
        return {"basalt_commit": g("rev-parse", "HEAD"), "basalt_describe": g("describe", "--tags"),
                "basalt_commit_date": g("log", "-1", "--format=%cs")}
    except Exception:
        return {"basalt_commit": None, "basalt_describe": None, "basalt_commit_date": None}


def main():
    try:
        jobs = [l.strip() for l in open("publish-jobs.txt") if l.strip() and not l.startswith("#")]
    except FileNotFoundError:
        jobs = []
    jobs = [j for j in jobs if os.path.isdir(f"jobs/{j}")]
    results = []
    if jobs:
        p = subprocess.run([sys.executable, "-I", "scratch/analyze.py"] + [f"jobs/{j}" for j in jobs],
                           capture_output=True, text=True, timeout=1800)
        for line in p.stdout.splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            r.pop("trial", None)
            results.append(r)
    infos = [job_info(j) for j in jobs]
    starts = [i["started"] for i in infos if i["started"]]
    series, live = sampler(min(starts) - 300 if starts else 0)
    print(json.dumps({
        "generated": round(time.time()),
        **basalt_build(),
        "jobs": infos,
        "results": results,
        "running": [r for j in jobs for r in running_trials(j)],
        "live": live,
        "series": series,
    }, separators=(",", ":")))


if __name__ == "__main__":
    main()
