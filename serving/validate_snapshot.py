"""Verify snapshot schemas, row counts and referential integrity with DuckDB."""

import argparse
import json
import logging
import re
from pathlib import Path

import duckdb


LOGGER = logging.getLogger(__name__)
SPARK_TYPES = {
    "boolean": "BOOLEAN", "date": "DATE", "double": "DOUBLE", "float": "FLOAT",
    "integer": "INTEGER", "long": "BIGINT", "short": "SMALLINT",
    "byte": "TINYINT", "string": "VARCHAR", "binary": "BLOB",
}

REFERENCE_CHECKS = {
    "fct_war_results.id_clan": ("dim_clan", "id_clan"),
    "fct_war_player_participation.id_player": ("dim_player", "id_player"),
    "fct_war_attacks.id_attacker": ("dim_player", "id_player"),
}


def expected_columns(schema, table):
    if not isinstance(schema, dict) or schema.get("type") != "struct":
        raise ValueError(f"Esquema no válido para {table}.")
    fields = schema.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ValueError(f"No hay campos en el esquema de {table}.")
    columns = []
    for field in fields:
        if not isinstance(field, dict) or not isinstance(field.get("name"), str):
            raise ValueError(f"Campo no válido en el esquema de {table}.")
        kind = field.get("type")
        if isinstance(kind, str) and re.fullmatch(r"decimal\([0-9]+,[0-9]+\)", kind):
            duckdb_type = kind.upper()
        elif isinstance(kind, str) and kind in SPARK_TYPES:
            duckdb_type = SPARK_TYPES[kind]
        else:
            raise ValueError(f"Tipo de columna no admitido en {table}.{field['name']}.")
        columns.append((field["name"], duckdb_type))
    return columns


def validate_snapshot(root, manifest=None):
    if manifest is None:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))

    total = 0
    with duckdb.connect(":memory:", config={"threads": 2}) as con:
        for table, metadata in manifest["tables"].items():
            file = root / metadata["file"]
            with file.open("rb") as stream:
                header = stream.read(4)
                stream.seek(-4, 2)
                footer = stream.read(4)
            if header != b"PAR1" or footer != b"PAR1":
                raise ValueError(f"El fichero no tiene una cabecera y un pie Parquet válidos: {table}.")
            relation = con.read_parquet(str(file))
            columns = list(zip(relation.columns, map(str, relation.types)))
            if columns != expected_columns(metadata.get("schema"), table):
                raise ValueError(f"El esquema Parquet no coincide con el manifiesto: {table}.")
            dimension_id = {"dim_clan": "id_clan", "dim_player": "id_player"}.get(table)
            if dimension_id and (dimension_id, "DECIMAL(20,0)") not in columns:
                raise ValueError(f"{table}.{dimension_id} debe ser DECIMAL(20,0).")
            relation.create_view(table)
            rows = relation.count("*").fetchall()[0][0]
            if rows != metadata["rows"]:
                raise ValueError(f"Número de filas incorrecto en {table}: {rows} != {metadata['rows']}.")
            total += rows

        if total != manifest["total_rows"]:
            raise ValueError(f"Total de filas incorrecto: {total} != {manifest['total_rows']}.")

        for foreign_key, (dimension, identifier) in REFERENCE_CHECKS.items():
            fact, column = foreign_key.split(".")
            failures = con.execute(f"""
                select count(*)
                from {fact} f
                left join {dimension} d on f.{column} = d.{identifier}
                where d.{identifier} is null
            """).fetchone()[0]
            if failures:
                raise ValueError(f"Integridad referencial en {foreign_key}: {failures} filas sin dimensión.")

    LOGGER.info("Validación correcta: %s tablas, %s registros.", len(manifest["tables"]), total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    validate_snapshot(parser.parse_args().root)
