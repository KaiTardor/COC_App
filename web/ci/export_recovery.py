"""Exporta el estado público de recuperación (solo columnas públicas)."""

import argparse
import json
import os
from pathlib import Path

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState


PUBLIC_COLUMNS = (
    "clan_tag",
    "recovery_status",
    "months_from",
    "months_to",
    "last_recovered_month",
    "updated_at",
)


def execute_sql(statement, warehouse_id):
    client = WorkspaceClient()
    response = client.statement_execution.execute_statement(
        warehouse_id=warehouse_id,
        statement=statement,
        wait_timeout="30s",
    )

    if response.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"Consulta fallida: {response.status.state}")

    return response.result.data_array or [] if response.result else []


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--catalog", default=os.environ.get("CATALOG", "dev_coc"))
    parser.add_argument("--warehouse-id",
                        default=os.environ.get("DATABRICKS_WAREHOUSE_ID"))
    args = parser.parse_args()

    if args.catalog not in {"dev_coc", "pro_coc"}:
        parser.error("Catálogo no válido")

    rows = execute_sql(
        f"""
        SELECT {", ".join(PUBLIC_COLUMNS)}
        FROM {args.catalog}.control.clan_war_recovery_requests
        ORDER BY clan_tag
        """,
        args.warehouse_id,
    )

    document = {
        "rows": [dict(zip(PUBLIC_COLUMNS, row)) for row in rows],
        "note": "Ventana reciente de recuperación automática. "
                "ClanReport muestra el histórico completo disponible.",
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
    print(f"recovery rows: {len(document['rows'])}")


if __name__ == "__main__":
    main()
