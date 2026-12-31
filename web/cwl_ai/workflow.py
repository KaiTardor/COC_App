from collections.abc import Callable
from typing import TypedDict

from langgraph.graph import END, START, StateGraph


class State(TypedDict, total=False):
    evidence: dict
    selected: list[str]
    attempts: int
    source: str


def build_workflow(select_ids: Callable[[dict], list[str]] | None = None):
    def select(state: State) -> dict:
        return {
            "selected": select_ids(state["evidence"]),
            "attempts": state.get("attempts", 0) + 1,
            "source": "selector",
        }

    def validate(state: State) -> str:
        ids = state["selected"]
        valid = (
            1 <= len(ids) <= 3
            and len(set(ids)) == len(ids)
            and all(key in state["evidence"] for key in ids)
        )
        if valid:
            return END
        return "select" if state["attempts"] < 2 else "baseline"

    def baseline(state: State) -> dict:
        evidence = state["evidence"]
        selected = [key for key in ("results", "attack_usage") if key in evidence]
        matchups = [key for key in evidence if key.startswith("matchup_")]
        if matchups:
            selected.append(max(matchups, key=lambda key: evidence[key]["scored_attacks"]))
        return {"selected": selected, "source": "baseline" if selected else "no_data"}

    graph = StateGraph(State)
    graph.add_node("select", select)
    graph.add_node("baseline", baseline)
    graph.add_conditional_edges(
    START,
    lambda state: "select" if select_ids is not None and state["evidence"] else "baseline",
    ["select", "baseline"],
    )
    graph.add_conditional_edges("select", validate, [END, "select", "baseline"])
    graph.add_edge("baseline", END)
    return graph.compile()