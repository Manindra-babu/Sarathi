from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from graph.action_proposer import action_proposer_node
from graph.agents.browser import browser_agent_node
from graph.agents.github import github_agent_node
from graph.agents.gmail import gmail_agent_node
from graph.agents.monitor import monitor_agent_node
from graph.agents.route import route_agent_node
from graph.approval_gate import approval_gate_node
from graph.executor import executor_node
from graph.planner import planner_node
from graph.router import router_node
from graph.state import SarathiState
from graph.summarizer import summarizer_node
from graph.verifier import verifier_node

INTENT_TO_NODE = {
    "gmail_triage": "gmail",
    "web_verify": "browser",
    "route_plan": "route",
    "github_intel": "github",
    "monitor": "monitor",
}


def _fan_out(state: SarathiState) -> list[Send]:
    intents = state.get("intent") or ["web_verify"]
    sends: list[Send] = []
    seen: set[str] = set()
    for intent in intents:
        node = INTENT_TO_NODE.get(intent, "browser")
        if node not in seen:
            seen.add(node)
            sends.append(Send(node, state))
    return sends or [Send("browser", state)]


def _route_after_proposer(state: SarathiState) -> str:
    if state.get("pending_actions"):
        return "approval_gate"
    return "summarizer"


def build_sarathi_graph(checkpointer=None):
    builder = StateGraph(SarathiState)

    builder.add_node("router", router_node)
    builder.add_node("planner", planner_node)
    builder.add_node("gmail", gmail_agent_node)
    builder.add_node("browser", browser_agent_node)
    builder.add_node("route", route_agent_node)
    builder.add_node("github", github_agent_node)
    builder.add_node("monitor", monitor_agent_node)
    builder.add_node("verifier", verifier_node)
    builder.add_node("action_proposer", action_proposer_node)
    builder.add_node("approval_gate", approval_gate_node)
    builder.add_node("executor", executor_node)
    builder.add_node("summarizer", summarizer_node)

    builder.add_edge(START, "router")
    builder.add_edge("router", "planner")
    builder.add_conditional_edges("planner", _fan_out, ["gmail", "browser", "route", "github", "monitor"])

    for agent_node in ("gmail", "browser", "route", "github", "monitor"):
        builder.add_edge(agent_node, "verifier")

    builder.add_edge("verifier", "action_proposer")
    builder.add_conditional_edges(
        "action_proposer",
        _route_after_proposer,
        {"approval_gate": "approval_gate", "summarizer": "summarizer"},
    )
    builder.add_edge("approval_gate", "executor")
    builder.add_edge("executor", "summarizer")
    builder.add_edge("summarizer", END)

    return builder.compile(checkpointer=checkpointer, interrupt_before=["executor"])
