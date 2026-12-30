import sys
import time
import uuid

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from dotenv import load_dotenv
from langchain.agents.middleware import ModelCallLimitMiddleware, ModelRetryMiddleware, wrap_tool_call
from langchain_core.messages import ToolMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from tools import (
    INCIDENTS,
    apply_file_fix,
    apply_sql_fix,
    find_changed_files,
    read_app_file,
    run_health_check,
    run_sql,
    search_log,
    try_file_fix,
    try_sql_fix,
)

load_dotenv()

model = ChatGoogleGenerativeAI(model="gemini-3.1-flash-lite")



current = {"incident": ""}


@wrap_tool_call
def check_incident_name(request, handler):
    call = request.tool_call
    print(time.strftime("%H:%M:%S"), call["name"], str(call["args"])[:150])
    right_name = current["incident"]

    # Work for a helper: always add the incident name to the task
    if call["name"] == "task":
        task = f"Incident: {right_name}\n{call['args']['description']}"
        new_call = {**call, "args": {**call["args"], "description": task}}
        return handler(request.override(tool_call=new_call))

    # All other tools: stop if the incident name is wrong
    if call["args"].get("incident") != right_name:
        return ToolMessage(
            content=f"Wrong incident name. This task is about {right_name}. Use that name.",
            tool_call_id=call["id"],
        )
    return handler(request)


# Turn off the library's own file tools, so the agents use only our tools.
register_harness_profile(
    "google_genai",
    HarnessProfile(
        excluded_tools=frozenset(["ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep"]),
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
        extra_middleware=[
            ModelRetryMiddleware(max_retries=5, on_failure="error"),
            ModelCallLimitMiddleware(run_limit=15),
            check_incident_name,
        ],
    ),
)

log_reader = {
    "name": "log-reader",
    "description": "Searches the app log. Finds errors, and when the behaviour changed.",
    "system_prompt": (
        "You read application logs with search_log. Search for 'error' first. "
        "If there are no errors, search for 'created' and 'paid' and look for strange numbers. "
        "Quote the exact log line as proof. Use only facts from the log. "
        "Always report the time of the first error."
    ),
    "tools": [search_log],
}

code_checker = {
    "name": "code-checker",
    "description": "Reads the app's code and settings: app.py, gateway.py and config.json.",
    "system_prompt": (
        "You check code and settings with read_app_file. Read config.json, app.py and gateway.py. "
        "Look for wrong values and wrong logic that explain the problem. "
        "Give the file name, line number and exact line as proof. "
        "Always report when each file was last changed."
    ),
    "tools": [read_app_file],
}

data_checker = {
    "name": "data-checker",
    "description": "Looks inside the database: table columns, prices, stock, orders and payments.",
    "system_prompt": (
        "You check the database with run_sql. First run: SELECT sql FROM sqlite_master. "
        "Then look for missing columns and wrong values. "
        "Give the query and its result as proof."
    ),
    "tools": [run_sql],
}



fix_tester = {
    "name": "fix-tester",
    "description": "Tests a fix on a safe copy of the app. Tell it the incident, the root cause and the fix.",
    "system_prompt": (
        "You test fixes on a safe copy. Use try_file_fix for app.py or config.json, "
        "and try_sql_fix for the database. Make the smallest change that fixes the root cause. "
        "If config.json has a wrong value, fix config.json. Never write that value into app.py. "
        "If the result is APP IS BROKEN, try a better fix, at most 3 times. "
        "Report the exact tool name and values that worked, and the health check result."
    ),
    "tools": [read_app_file, run_sql, try_file_fix, try_sql_fix],
}



main_agent = create_deep_agent(
    model=model,
    tools=[apply_file_fix, apply_sql_fix],
    subagents=[log_reader, code_checker, data_checker, fix_tester],
    interrupt_on={"apply_file_fix": True, "apply_sql_fix": True},
    checkpointer=InMemorySaver(),
    system_prompt=(
        "You are the lead investigator for a broken payment app. "
        "Give each helper a clear task and always include the incident name. "
        "Compare what they find, and decide the one root cause. "
        "The error message is only a symptom, so explain what made it happen. "
        "Something changed just before the failures started, and that change is the cause. "
        "Compare file change times with the first failure. If no file changed, check the database. "
        "When you know the cause, ask fix-tester to test a fix. "
        "Only if it reports APP IS HEALTHY, call apply_file_fix or apply_sql_fix with the same values. "
        "If the human rejects the fix, do not try again. "
        "Finish with exactly three lines, starting with CAUSE:, PROOF: and FIX:. "
        "In CAUSE, write one full sentence: what changed while the app was running, and in which file or table. "
        "If you fix it in another place, CAUSE still names the file that changed. "
        "If config.json has a wrong value, fix config.json. Never write that value into app.py."
    ),
)


def show_steps(messages):
    for message in messages:
        if message.type == "ai":
            for call in message.tool_calls:
                if call["name"] == "task":
                    print("\nMAIN AGENT ASKS:", call["args"]["subagent_type"], "-", call["args"]["description"])
        elif message.type == "tool":
            print("\nANSWER:", message.text)


def ask_human(action):
    print("\n=== APPROVAL NEEDED:", action["name"], "===")
    for name, value in action["args"].items():
        print(f"{name}: {value}")
    answer = input("Change the real app? (yes/no): ")
    return answer.strip().lower() == "yes"

def investigate(incident, approve=ask_human):
    current["incident"] = incident
    alert = run_health_check(INCIDENTS / incident)
    changed_files = find_changed_files(INCIDENTS / incident)
    question = f"Incident: {incident}\nHealth check result:\n{alert}\n{changed_files}\nFind the root cause and fix it."
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = main_agent.invoke({"messages": [{"role": "user", "content": question}]}, config)
    show_steps(result["messages"])

    # The agent stops here every time it wants to change the real app
    while "__interrupt__" in result:
        decisions = []
        for action in result["__interrupt__"][0].value["action_requests"]:
            if approve(action):
                decisions.append({"type": "approve"})
            else:
                decisions.append({"type": "reject", "message": "The human said no. Do not try again."})

        already_shown = len(result["messages"])
        result = main_agent.invoke(Command(resume={"decisions": decisions}), config)
        show_steps(result["messages"][already_shown:])

    return result["messages"][-1].text


if __name__ == "__main__":
    print("\nFINAL ANSWER:\n" + investigate(sys.argv[1]))