import argparse
import json

from .publication import read_manifest
from .tools import get_attack_matchups, get_cwl_summary
from .workflow import build_workflow


def analyze_season(tag: str, season: str) -> dict:
    manifest = read_manifest()
    summary = get_cwl_summary(tag, season, manifest=manifest)
    matchups = get_attack_matchups(tag, season, manifest=manifest)
    evidence = {**summary["evidence"], **matchups["evidence"]}
    result = build_workflow().invoke({"evidence": evidence})

    return {
        "clan_tag": tag,
        "season": season,
        "snapshot_id": manifest["snapshot_id"],
        "observed_wars": summary["observed_wars"],
        "source": result["source"],
        "findings": [
            {"id": key, **evidence[key]} for key in result["selected"]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analiza una temporada CWL en DEV.")
    parser.add_argument("--clan", required=True, help="Tag del clan")
    parser.add_argument("--season", required=True, help="Temporada en formato YYYY-MM")
    args = parser.parse_args()
    tag = "#" + args.clan.strip().upper().lstrip("#")
    print(json.dumps(analyze_season(tag, args.season), indent=2, ensure_ascii=False))
