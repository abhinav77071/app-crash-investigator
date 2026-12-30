# Runs the agent on every incident and saves the results.
import json
import time
from pathlib import Path

from langchain_core.callbacks import get_usage_metadata_callback

from agents import investigate, model
from tools import INCIDENTS, run_health_check

RESULTS_FILE = Path(__file__).parent / f"results_{model.model}.json"

def approve_all(action):
    print("\nTEST MODE, auto yes:", action["name"])
    return True

def score_one(incident):
    start = time.time()
    with get_usage_metadata_callback() as usage:
        final_answer = investigate(incident, approve=approve_all)
    seconds = round(time.time() - start)

    counts = usage.usage_metadata.values()
    return {
        "fixed": "APP IS HEALTHY" in run_health_check(INCIDENTS / incident),
        "seconds": seconds,
        "input_tokens": sum(count["input_tokens"] for count in counts),
        "output_tokens": sum(count["output_tokens"] for count in counts),
        "final_answer": final_answer,
    }


results = {}
if RESULTS_FILE.exists():
    results = json.loads(RESULTS_FILE.read_text(encoding="utf-8"))

for folder in sorted(INCIDENTS.iterdir()):
    incident = folder.name
    if incident in results:
        continue
    if "APP IS HEALTHY" in run_health_check(folder):
        print(f"\n{incident} is not broken. Run make_faults.py first.")
        break

    print(f"\n######## {incident} ########")
    try:
        results[incident] = score_one(incident)
    except Exception as error:
        print(f"\nSTOPPED at {incident}: {str(error)[:300]}")
        break
    RESULTS_FILE.write_text(json.dumps(results, indent=2), encoding="utf-8")


print("\n======== SCORE:", model.model, "========")
for incident, result in results.items():
    status = "FIXED" if result["fixed"] else "NOT FIXED"
    tokens = result["input_tokens"] + result["output_tokens"]
    print(f"{incident}  {status:<9}  {result['seconds']} s  {tokens} tokens")
fixed_count = sum(result["fixed"] for result in results.values())
print(f"Fixed {fixed_count} of {len(results)}")