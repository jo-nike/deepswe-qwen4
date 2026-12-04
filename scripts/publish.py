"""Publisher loop: snapshot the run over ssh, write data.json, commit and push when something changed.

Usage: python3 scripts/publish.py [--once] [--interval SECONDS]
Reads the ssh target and the remote run directory from .publisher/config (gitignored), two lines:
    HOST=user@host
    RUN_DIR=/path/to/run
scripts/collect.py is piped to the remote python over ssh, so nothing has to be installed there and the
remote side never needs GitHub credentials.
"""
import json, os, subprocess, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(REPO, ".publisher", "config")


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def config():
    c = {}
    for line in open(CFG):
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.strip().split("=", 1)
            c[k] = v
    return c["HOST"], c["RUN_DIR"]


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, timeout=180)


def once():
    host, run_dir = config()
    with open(os.path.join(REPO, "scripts", "collect.py"), "rb") as f:
        p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=20", host,
                            f"cd {run_dir} && python3 -I -"], stdin=f, capture_output=True, timeout=1800)
    if p.returncode != 0:
        log("collect failed", p.returncode, p.stderr.decode(errors="replace")[-500:])
        return False
    new = json.loads(p.stdout)
    path = os.path.join(REPO, "data.json")
    try:
        old = json.load(open(path))
    except Exception:
        old = None
    strip = lambda d: {k: v for k, v in d.items() if k != "generated"} if d else None
    if strip(old) == strip(new):
        log("no change")
        return True
    with open(path, "w") as f:
        json.dump(new, f, separators=(",", ":"))
    fin = len(new["results"])
    passed = sum(1 for r in new["results"] if r.get("reward") == 1)
    msg = f"data: {fin} finished, {passed} passed, {len(new['running'])} running"
    git("add", "data.json")
    c = git("commit", "-q", "-m", msg)
    if c.returncode != 0:
        log("commit failed", c.stdout, c.stderr)
        return False
    for attempt in range(3):
        pu = git("push", "-q", "origin", "main")
        if pu.returncode == 0:
            log("pushed:", msg)
            return True
        log("push failed, retrying", pu.stderr.strip()[-300:])
        git("pull", "-q", "--rebase", "origin", "main")
        time.sleep(10)
    return False


def main():
    interval = 360
    if "--interval" in sys.argv:
        interval = int(sys.argv[sys.argv.index("--interval") + 1])
    if "--once" in sys.argv:
        sys.exit(0 if once() else 1)
    log(f"publisher started, every {interval}s")
    while True:
        try:
            once()
        except Exception as e:  # keep the loop alive through network blips
            log("error:", repr(e))
        time.sleep(interval)


if __name__ == "__main__":
    main()
