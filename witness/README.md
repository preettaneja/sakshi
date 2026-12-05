# Public witness log

`checkpoints.jsonl` is a copy of the server's signed checkpoints, written by `tools/witness.py` from a place the
server operator does not control (this repository, via `.github/workflows/witness.yml`).

Why it matters: a checkpoint is a signed fingerprint of every record up to a point in time. Once its hash is
published here, the operator cannot quietly rewrite the ledger before that point. Any later difference makes the
witness job fail, and anyone can compare this file with `GET /api/checkpoints` or run `python sakshi/verifier.py <url>`.

`checkpoints.jsonl` appears after the first run; nothing is witnessed until a server is connected: set the repository variable `SAKSHI_URL` to the deployed URL.
You can also witness by hand, or publish a checkpoint hash in a tweet or a newspaper notice.

**Demo resets.** The live demo runs on Render's free plan, whose disk is wiped when the service restarts, so the
server comes back with a new signing key and a freshly seeded ledger. The workflow runs the witness with `--demo`:
a key change opens a new epoch instead of failing. The previous key and checkpoints move to `epochs/<time>/` and
the reset is recorded in `resets.log`, so every reset stays public. A rewritten or truncated history under the same
key still fails the job. A real deployment keeps its key on a persistent `/data` volume and runs without `--demo`,
where any key change is an alarm.
