# Public witness log

`checkpoints.jsonl` is a copy of the server's signed checkpoints, written by `tools/witness.py` from a place the
server operator does not control (this repository, via `.github/workflows/witness.yml`).

Why it matters: a checkpoint is a signed fingerprint of every record up to a point in time. Once its hash is
published here, the operator cannot quietly rewrite the ledger before that point. Any later difference makes the
witness job fail, and anyone can compare this file with `GET /api/checkpoints` or run `python sakshi/verifier.py <url>`.

`checkpoints.jsonl` appears after the first run; nothing is witnessed until a server is connected: set the repository variable `SAKSHI_URL` to the deployed URL.
You can also witness by hand, or publish a checkpoint hash in a tweet or a newspaper notice.
