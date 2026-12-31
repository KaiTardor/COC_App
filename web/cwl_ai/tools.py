from .metrics import summarize_attack_usage, summarize_matchups, summarize_results
from .publication import read_clan_attacks, read_clan_history, read_manifest


def get_cwl_summary(tag: str, season: str, *, manifest: dict | None = None) -> dict:
    """Devuelve el balance y el uso de ataques CWL del clan en la temporada."""
    snapshot_id, history = read_clan_history(tag, manifest=manifest)
    rows = [
        row for row in history
        if row["war_type"] == "cwl" and str(row["month"])[:7] == season
    ]

    results = summarize_results(rows)
    usage = summarize_attack_usage(rows)

    evidence = {}
    if results["sample"] > 0:
        evidence["results"] = results
    if usage["measured_wars"] > 0:
        evidence["attack_usage"] = usage

    return {
        "snapshot_id": snapshot_id,
        "clan_tag": tag,
        "season": season,
        "observed_wars": len(rows),
        "evidence": evidence,
    }

def get_attack_matchups(tag: str, season: str, *, manifest: dict | None = None) -> dict:
    """Devuelve las tasas de triples por cruce TH×TH para una temporada CWL."""
    if manifest is None:
        manifest = read_manifest()

    attacks = read_clan_attacks(tag, manifest=manifest)
    rows = [
        row for row in attacks
        if row["war_type"] == "cwl" and str(row["month"])[:7] == season
    ]

    return {
        "snapshot_id": manifest["snapshot_id"],
        "clan_tag": tag,
        "season": season,
        "evidence": summarize_matchups(rows),
    }