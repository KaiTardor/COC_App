from collections import Counter


def summarize_results(rows: list[dict]) -> dict:
    results = Counter(row.get("result") for row in rows)
    wins = results["win"]
    losses = results["lose"]
    ties = results["tie"]
    sample = wins + losses + ties

    return {
        "wars": len(rows),
        "wins": wins,
        "losses": losses,
        "ties": ties,
        "sample": sample,
        "win_rate": 100 * wins / sample if sample else None,
    }


def summarize_attack_usage(rows: list[dict]) -> dict:
    measured = [
        row for row in rows
        if type(row.get("attacks_used")) is int
        and type(row.get("attacks_available")) is int
    ]

    used = sum(row["attacks_used"] for row in measured)
    available = sum(row["attacks_available"] for row in measured)

    return {
        "measured_wars": len(measured),
        "used": used if measured else None,
        "available": available if measured else None,
        "usage_rate": 100 * used / available if available else None,
    }


def summarize_matchups(rows: list[dict], min_attacks: int = 10) -> dict:
    scored = Counter()
    triples = Counter()

    for row in rows:
        attacker = row.get("attacker_th")
        defender = row.get("defender_th")
        stars = row.get("stars")
        if attacker is None or defender is None or stars not in (0, 1, 2, 3):
            continue

        pair = (attacker, defender)
        scored[pair] += row["attacks"]
        if stars == 3:
            triples[pair] += row["attacks"]

    evidence = {}
    for (attacker, defender), sample in scored.most_common():
        if sample < min_attacks:
            continue
        count = triples[(attacker, defender)]
        evidence[f"matchup_{attacker}_{defender}"] = {
            "attacker_th": attacker,
            "defender_th": defender,
            "scored_attacks": sample,
            "triples": count,
            "triple_rate": 100 * count / sample,
        }
    return evidence
