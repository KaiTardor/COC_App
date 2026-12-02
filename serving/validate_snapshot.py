"""Validación analítica de snapshots con DuckDB."""

import argparse
import json

from pathlib import Path

import duckdb


def validate_snapshot(root):

    manifest = json.loads(
        (root / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    con = duckdb.connect(":memory:")

    total = 0

    try:

        for table, metadata in manifest["tables"].items():

            path = root / metadata["file"]

            relation = con.read_parquet(str(path))

            relation.create_view(table)

            rows = con.execute(
                f'SELECT count(*) FROM "{table}"'
            ).fetchall()[0][0]

            assert rows == metadata["rows"], table

            total += rows

            print(
                f"OK | {table:32} | "
                f"{rows:>10,} filas"
            )

        assert total == manifest["total_rows"]

        print("\n=== VALIDACIÓN DE IDENTIFICADORES ===")

        print(
            con.execute("""
                describe select id_clan
                from dim_clan
            """).fetchall()
        )

        print(
            con.execute("""
                describe select id_player
                from dim_player
            """).fetchall()
        )

        print("\n=== INTEGRIDAD REFERENCIAL ===")

        checks = {
            "war_results_clans": """
                select count(*)
                from fct_war_results f
                left join dim_clan d
                    on f.id_clan = d.id_clan
                where d.id_clan is null
            """,
            "participation_players": """
                select count(*)
                from fct_war_player_participation f
                left join dim_player d
                    on f.id_player = d.id_player
                where d.id_player is null
            """,
            "attacker_players": """
                select count(*)
                from fct_war_attacks f
                left join dim_player d
                    on f.id_attacker = d.id_player
                where d.id_player is null
            """,
        }

        for name, query in checks.items():

            failures = con.execute(query).fetchall()[0][0]

            print(f"{name}: {failures} errores")

            assert failures == 0, name

        print("\n=== VALIDACIÓN COMPLETADA ===")
        print("Tablas:", len(manifest["tables"]))
        print("Registros:", f"{total:,}")

    finally:

        con.close()


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--root",
        required=True,
        type=Path,
    )

    args = parser.parse_args()

    validate_snapshot(args.root)
