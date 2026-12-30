# Tools: small functions that the agent can call.
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
INCIDENTS = Path(__file__).parent / "incidents"


def search_log(incident: str, word: str) -> str:
    """Search the app log of one incident for a word, for example "error".
    Returns how many lines matched, with the first 10 and the last 10."""
    log_file = INCIDENTS / incident / "logs" / "app.log"
    lines = log_file.read_text(encoding="utf-8").splitlines()

    matches = []
    for line in lines:
        if word.lower() in line.lower():
            matches.append(line)

    if len(matches) == 0:
        return f"No lines contain '{word}'"
    if len(matches) > 20:
        matches_to_show = matches[:10] + ["..."] + matches[-10:]
    else:
        matches_to_show = matches
    return f"{len(matches)} lines found:\n" + "\n".join(matches_to_show)



ALLOWED_FILES = ["app.py", "gateway.py", "config.json"]


def read_app_file(incident: str, file_name: str) -> str:
    """Read one file of the broken app, with line numbers and the time it was last changed.
    file_name must be app.py, gateway.py or config.json."""
    if file_name not in ALLOWED_FILES:
        return f"Not allowed. Choose one of {ALLOWED_FILES}"

    path = INCIDENTS / incident / file_name
    changed = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
    text = path.read_text(encoding="utf-8")

    numbered = [f"{file_name} was last changed at {changed}"]
    for number, line in enumerate(text.splitlines(), start=1):
        numbered.append(f"{number}: {line}")
    return "\n".join(numbered)


def run_sql(incident: str, query: str) -> str:
    """Run one read-only SQL query on the shop.db database of one incident.
    To see all tables and columns, use: SELECT sql FROM sqlite_master"""
    db_file = INCIDENTS / incident / "shop.db"
    conn = sqlite3.connect(db_file.as_uri() + "?mode=ro", uri=True)
    try:
        rows = conn.execute(query).fetchmany(20)
        if len(rows) == 0:
            return "No rows found"
        return "\n".join(str(row) for row in rows)
    except sqlite3.Error as error:
        return f"SQL error: {error}"
    finally:
        conn.close()

        # app.py and config.json are ours to fix. gateway.py belongs to the payment company.
FIXABLE_FILES = ["app.py", "config.json"]


def change_file(folder, file_name, old_text, new_text):
    if file_name not in FIXABLE_FILES:
        return f"Not allowed. You can only change {FIXABLE_FILES}"

    path = folder / file_name
    text = path.read_text(encoding="utf-8")
    if text.count(old_text) != 1:
        return f"old_text was found {text.count(old_text)} times in {file_name}. It must be found exactly once."

    path.write_text(text.replace(old_text, new_text), encoding="utf-8")
    return "Changed"


def change_database(folder, sql):
    conn = sqlite3.connect(folder / "shop.db")
    try:
        conn.execute(sql)
        conn.commit()
        return "Changed"
    except sqlite3.Error as error:
        return f"SQL error: {error}"
    finally:
        conn.close()


def run_health_check(folder):
    result = subprocess.run([sys.executable, "check.py"], cwd=folder, capture_output=True, text=True)
    return result.stdout


def try_file_fix(incident: str, file_name: str, old_text: str, new_text: str) -> str:
    """Test a fix in app.py or config.json on a safe copy, then run the health check.
    old_text must be copied exactly from the file, without the line number. The real app is not changed."""
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / incident
        shutil.copytree(INCIDENTS / incident, copy)
        answer = change_file(copy, file_name, old_text, new_text)
        if answer != "Changed":
            return answer
        return run_health_check(copy)


def try_sql_fix(incident: str, sql: str) -> str:
    """Test a database fix, one SQL command, on a safe copy, then run the health check.
    The real database is not changed."""
    with tempfile.TemporaryDirectory() as temp:
        copy = Path(temp) / incident
        shutil.copytree(INCIDENTS / incident, copy)
        answer = change_database(copy, sql)
        if answer != "Changed":
            return answer
        return run_health_check(copy)

def apply_file_fix(incident: str, file_name: str, old_text: str, new_text: str, reason: str) -> str:
    """Change app.py or config.json in the REAL app. A human must approve it first.
    reason is the root cause in one short sentence, so the human can decide."""
    if "APP IS HEALTHY" not in try_file_fix(incident, file_name, old_text, new_text):
        return "Refused: this fix did not pass the health check on a safe copy."
    change_file(INCIDENTS / incident, file_name, old_text, new_text)
    return run_health_check(INCIDENTS / incident)


def apply_sql_fix(incident: str, sql: str, reason: str) -> str:
    """Change the REAL database with one SQL command. A human must approve it first.
    reason is the root cause in one short sentence, so the human can decide."""
    if "APP IS HEALTHY" not in try_sql_fix(incident, sql):
        return "Refused: this fix did not pass the health check on a safe copy."
    change_database(INCIDENTS / incident, sql)
    return run_health_check(INCIDENTS / incident)


def find_changed_files(folder):
    # The first log line tells us when the app started running
    first_line = (folder / "logs" / "app.log").read_text(encoding="utf-8").splitlines()[0]
    app_started = datetime.strptime(first_line[:23], "%Y-%m-%d %H:%M:%S,%f")

    changed = []
    for file_name in ALLOWED_FILES:
        changed_at = datetime.fromtimestamp((folder / file_name).stat().st_mtime)
        if changed_at > app_started:
            changed.append(f"{file_name} at {changed_at:%Y-%m-%d %H:%M:%S}")

    if len(changed) == 0:
        return "No file changed while the app was running. Check the database."
    return "Changed while the app was running: " + ", ".join(changed)
