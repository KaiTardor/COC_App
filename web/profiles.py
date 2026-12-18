"""Batch the existing profile projections, keeping their row order."""

from itertools import groupby
from types import FunctionType

from app.queries import profiles

from .contract import slot


HEADER_BUCKETS = 512
HISTORY_BUCKETS = 1024


def build_headers(writer, kind, dimensions):
    # Unlike search, direct links may resolve a clan with no published wars.
    writer.buckets(f"profile/{kind}", (
        (tag, [identifier, name, badge, level, wars > 0] if kind == "clan"
         else [identifier, name, level])
        for identifier, tag, name, _, badge, level, wars in dimensions
    ), HEADER_BUCKETS)


def batch_statement(function, alias, kind, *, capped=False):
    """Capture the production projection without changing its module or query path."""
    statement = []

    class Captured:
        def to_pandas(self):
            return None

    def query(_snapshot, sql, _parameters):
        statement.append(sql)
        return Captured()

    local_function = FunctionType(function.__code__, {**function.__globals__, "query": query})
    local_function(None, None, None, None)
    sql, = statement
    tag = f"{alias}.{kind}_tag"
    cut = f"where {tag} = ?"
    if sql.count(cut) != 1 or sql.count("order by ") != 1:
        raise ValueError(f"Unexpected query structure: {function.__name__}")
    head, tail = sql.split("order by ")
    projection, filters = head.split(cut)
    time_alias = "a" if capped else "w"
    if " ".join(filters.split()) != (
        f"and (? is null or {time_alias}.month_start_date = cast(? as date)) "
        f"and (? is null or {time_alias}.war_type = ?)"
    ):
        raise ValueError(f"Unexpected query filters: {function.__name__}")
    head = projection.replace("select ", f"select {tag} as entity_tag, ", 1)
    if kind == "clan" or capped:
        # Use the same joined dimension as the name; do not infer identity
        # from search results. The live Render projection stays unchanged.
        name, opponent = ("o.clan_name as opponent,", "o.clan_tag as opponent_tag,") if kind == "clan" else (
            "rival.player_name as rival,", "rival.player_tag as rival_tag,"
        )
        if head.count(name) != 1:
            raise ValueError(f"Unexpected opponent projection: {function.__name__}")
        head = head.replace(name, f"{name} {opponent}", 1)
    order = tail.strip()
    qualify = ""
    if capped:
        order = order.removesuffix("limit 250").strip()
        # A row outside the top 250 of its narrowest selection cannot be
        # visible under any broader month/mode selection either.
        qualify = (f"qualify row_number() over (partition by {tag}, a.month_start_date, "
                   f"a.war_type order by {order}) <= 250")
    if "limit" in order:
        raise ValueError(f"Unexpected query limit: {function.__name__}")
    return f"{head} where {tag} is not null {qualify} order by entity_tag, {order}"


def build_history(writer, con, dataset, function, alias, kind, *, capped=False):
    cursor = con.execute(batch_statement(function, alias, kind, capped=capped))
    fields = [column[0] for column in cursor.description][1:]
    buckets = [{} for _ in range(HISTORY_BUCKETS)]
    batches = iter(lambda: cursor.fetchmany(20_000), [])
    for tag, rows in groupby((row for batch in batches for row in batch), key=lambda row: row[0]):
        index = slot(tag, HISTORY_BUCKETS)
        buckets[index][tag] = [row[1:] for row in rows]
    for index, value in enumerate(buckets):
        writer.write(f"history/{dataset}/{index}.json", value)
    return fields


def history(reader, manifest, dataset, tag, month=None, war_type=None):
    rows = reader.bucket(f"history/{dataset}", tag, HISTORY_BUCKETS, [])
    fields = manifest["history_fields"][dataset]
    result = []
    for values in rows:
        row = dict(zip(fields, values))
        if (month is None or (row["month"] or "")[:7] == month[:7]) and (
            war_type is None or row["war_type"] == war_type
        ):
            result.append(row)
    return result[:250] if dataset == "player_attacks" else result
