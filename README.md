# App Crash Investigator

A deep agent that investigates a broken payment app, finds the root cause, tests a fix on a safe copy, and changes the real app only after a human says yes.

Built with [Deep Agents](https://github.com/langchain-ai/deepagents), LangGraph and Gemini.

## How it works

```mermaid
flowchart TD
    A[Health check fails] --> B[Main agent]
    B --> C[log-reader: app log]
    B --> D[code-checker: code and settings]
    B --> E[data-checker: read-only SQL]
    C --> B
    D --> B
    E --> B
    B --> F[fix-tester: tests the fix on a safe copy]
    F --> G{Human approves?}
    G -- yes --> H[Fix the real app, run health check again]
    G -- no --> I[Stop, nothing changes]
    H --> J[CAUSE, PROOF, FIX]
    I --> J
```

The main agent starts with the health check result and a list of files that changed while the app was running, like a deploy history.

## Results

Model: `gemini-3.1-flash-lite`. One run per fault. An app counts as healthy only when its health check passes after the fix. Causes and fixes were also compared one by one with the right answers, with help from an AI assistant.

| | 10 faults used while building | 10 new faults |
|---|---|---|
| App healthy after the fix | 10 of 10 | 10 of 10 |
| Right root cause | 9 of 10 | 9 of 10 |
| Clean fix | 9 of 10 | 8 of 10 |
| Median time | 99 s | 46.5 s |
| Tokens per fault (average) | 42,534 | 19,748 |

All 20 runs together would cost about $0.20 at paid prices.

The first column comes from an earlier version of the agent. Its two weak answers led to the changes below. The second column is the final version, on faults it had never seen.

### Where it was weak on the new faults

- **Payment limit (`incident_11`):** it found the lowered limit but set it to 25,000 instead of the original 100,000. The health check passed, but an order of 31,860 still failed.
- **Zero stock (`incident_19`):** it found the zero stock but gave a wrong reason for it, and guessed a new stock number.

A passing health check does not always mean a correct fix. That is why a human approves every change.

## Problems I hit and how I fixed them

| Problem | Fix |
|---|---|
| A helper worked on the wrong incident, and the agent looped for 40 minutes and 1.1 million tokens | Code adds the incident name to every task, blocks wrong names, and limits each agent to 15 model calls. The same fault then took 13,325 tokens |
| The agent wrote the tax rate into the code instead of fixing the setting | Clear rule: fix a wrong setting in the settings file |
| The agent blamed the file it fixed, not the file that changed | File times are now compared in code, not by the model |

## Safety

- Database queries by the helpers are read-only.
- Every fix is tested on a copy first. A fix that fails the health check is refused.
- Only the exact answer `yes` changes the real app.

## Run it

Needs Python 3.11 and a Gemini API key.

```text
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Create a file named `.env`:

```text
GOOGLE_API_KEY=your_key_here
```

Make the 20 broken apps, then investigate one:

```text
python make_faults.py
python agents.py incident_08
```

Score the agent on all faults. This mode approves fixes automatically:

```text
python score.py
```

Finished faults are saved in `results_<model>.json` and skipped next time. Delete that file to start again.

## Files

| File | What it does |
|---|---|
| `payment_app/` | Small shop app: orders, payments, refunds, health check |
| `make_faults.py` | Makes 20 broken copies of the app, one fault each |
| `tools.py` | Tools for logs, code, database and fixes |
| `agents.py` | Main agent, four helpers, approval step |
| `score.py` | Runs the agent on every fault and saves the results |
| `old_results.json` | Runs from before the loop was fixed |

## Limits

- The app is a small demo and I planted the faults myself. Real systems are bigger and messier.
- Each fault was run once, so scores can change a little between runs.
