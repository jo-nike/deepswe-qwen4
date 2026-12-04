# Qwen4-35B-A3B on DeepSWE v1.1 (stopped, partial)

**Stopped after 12 of 113 tasks on 2026-12-04.** Partial results from Basalt main `60e7b913`, not a final score; the run will be redone from scratch on a tagged Basalt release. The page shows the final snapshot and no longer updates.

A results page for a DeepSWE v1.1 run of `Qwen4-35B-A3B OpenUncensored NVFP4` (an abliterated Qwen4-35B-A3B, NVFP4 quant, served by Basalt on one RTX 5080 with 192 GB of RAM), set against Qwen's published 61.8% for Qwen4-35B-A3B. The server is Basalt built from unreleased main commit [`60e7b913`](https://github.com/jesdga95/basalt/commit/60e7b91310d5b22a0517015651438d84e0ff15a0) (`v0.6.2-516-g60e7b913`), since Qwen4 support needs 0.7.0; the pack is the maintainer's `jesdga/Qwen4-35B-A3B-Basalt` recipe on the OpenUncensored BF16 weights. The harness is Pier 0.3.1 with mini-swe-agent 2.4.6, all 113 tasks, one attempt each.

Page: https://jo-nike.github.io/deepswe-qwen4/

## Files

- `index.html` is the whole page: no build step, it fetches the three JSON files below (it re-fetched `data.json` every 3 minutes while the run was going).
- `data.json` is the final snapshot: one row of aggregate stats per finished task (result, tier, F2P/P2P counts, up to 20 failing test ids, times, steps, token counts), the tasks running now, the Basalt commit serving the run (`basalt_commit`), job progress, and the inference server's throughput and load over time.
- `tasks.json` holds the 113 task ids, titles, repos and languages from the benchmark's manifest, plus the 23 tasks Epoch AI's [review](https://epoch.ai/benchmarks/deepswe/review) flags as able to mark correct work as a fail.
- `leaderboard.json` holds per-task leaderboard stats (trials, passes, median steps, per-model pass counts), read once from the public [task pages](https://deepswe.datacurve.ai/) by `scripts/fetch_leaderboard.py`, 4 seconds apart.

## How data.json is produced

While the run was going, `scripts/publish.py` ran on my desktop. About every 6 minutes it pipes `scripts/collect.py` over ssh to the box running the benchmark, which read the run read-only (finished-trial stats, growing agent trajectories for the running tasks, a 15-second sampler of the inference server) and printed one JSON document. If anything changed, the publisher committed `data.json` and pushed. The benchmark box has no GitHub credentials. Six minutes keeps the page inside GitHub Pages' soft limit of 10 builds an hour.

Only aggregate numbers are published. Task instructions, agent transcripts and patches stay on the box; follow the task links to the official pages for the tasks themselves.

```
scripts/publisher.sh start | stop | restart | status
python3 scripts/publish.py --once     # one snapshot by hand
```

The publisher reads its ssh target and run directory from `.publisher/config` (gitignored), and the job list from a file on the benchmark box, so a new job shows up without code changes.

Page built with help from Claude.
