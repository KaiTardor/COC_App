"""Compare tag buckets, a lexicon scan, and a substring postings index."""

from collections import defaultdict

from .contract import slot


TAG_BUCKETS = 256
GRAM_BUCKETS = 768
LEXICON_ROWS = 512
LIMIT = 15
POOL = LIMIT + 1  # The exact-tag result may also be in the name results.
FIELDS = ("tag", "name", "badge_url", "level", "wars")


def dimensions(con, kind):
    """Same eligibility and sort keys as profiles.search_entities."""
    fact = {"clan": "fct_war_results", "player": "fct_war_player_participation"}[kind]
    visuals = "d.badge_url, d.clan_level" if kind == "clan" else "null, d.town_hall_level"
    return con.execute(f"""
        with counts as (select id_{kind}, count(*) as wars from {fact} group by 1)
        select cast(d.id_{kind} as varchar), d.{kind}_tag, d.{kind}_name,
               lower(d.{kind}_name), {visuals}, coalesce(wars, 0)
        from dim_{kind} d left join counts using (id_{kind})
        where d.{kind}_tag is not null
        order by lower(d.{kind}_name) nulls last, d.{kind}_tag
    """).fetchall()


def substrings(name, length):
    return {name[i:i + length] for i in range(len(name) - length + 1)}


def build_case_map(con, writer):
    maps = [{}, {}]
    for char, low, high in con.execute("""
        select c, lower(c), upper(c) from (
            select chr(i::integer) as c from range(1, 55296) t(i)
            union all
            select chr(i::integer) as c from range(57344, 1114112) t(i)
        ) where c <> lower(c) or c <> upper(c)
        order by c
    """).fetchall():
        if char != low:
            maps[0][char] = low
        if char != high:
            maps[1][char] = high
    writer.write("search/case.json", maps)


def build(writer, kind, dimensions):
    rows = []
    tag_index = {}
    exact_names = defaultdict(list)
    for _, tag, name, lower, badge, level, wars in dimensions:
        if kind == "clan" and not wars:
            continue
        tag_index[tag] = len(rows)
        if lower is not None and len(exact_names[lower]) < POOL:
            exact_names[lower].append(len(rows))
        rows.append([tag, name if name is not None else tag, badge, level, wars, lower])

    prefix = f"search/{kind}"
    writer.buckets(f"{prefix}/tag", tag_index.items(), TAG_BUCKETS)
    for i in range(0, len(rows), LEXICON_ROWS):
        writer.write(f"{prefix}/lex/{i // LEXICON_ROWS}.json", rows[i:i + LEXICON_ROWS])

    short = {}
    postings = defaultdict(list)
    for lower, ids in exact_names.items():
        for size in (1, 2, 3):
            for gram in substrings(lower, size):
                if gram != lower and len(short.setdefault(gram, [])) < POOL:
                    short[gram].extend(ids[:POOL - len(short[gram])])
                if size == 3 and len(lower) > 3:
                    postings[gram].append([lower, ids])
    # Exact-name matches sort before other substring matches.
    for gram in set(short) | {name for name in exact_names if 1 <= len(name) <= 3}:
        short[gram] = (exact_names.get(gram, []) + short.get(gram, []))[:POOL]
    writer.buckets(f"{prefix}/short", (
        (gram, [rows[i][:-1] for i in ids]) for gram, ids in short.items()
    ), GRAM_BUCKETS)
    writer.buckets(f"{prefix}/grams", postings.items(), GRAM_BUCKETS)
    return len(rows)


def lookup(reader, kind, term, count, strategy="grams"):
    prefix = f"search/{kind}"
    low, high = reader.get("search/case.json")
    lower = "".join(low.get(char, char) for char in term)
    tag = "#" + "".join(high.get(char, char) for char in term.lstrip("#"))
    exact = reader.bucket(f"{prefix}/tag", tag, TAG_BUCKETS)

    def row_at(i):
        return reader.get(f"{prefix}/lex/{i // LEXICON_ROWS}.json")[i % LEXICON_ROWS][:-1]

    found = [row_at(exact)] if exact is not None else []
    if not term.startswith("#"):
        if strategy == "scan" or not lower:
            matching = []
            for index in range((count + LEXICON_ROWS - 1) // LEXICON_ROWS):
                matching.extend(row for row in reader.get(f"{prefix}/lex/{index}.json")
                                if row[-1] is not None and lower in row[-1])
            matching.sort(key=lambda row: row[-1] != lower)
            found.extend(row[:-1] for row in matching[:LIMIT + 1])
        elif len(lower) <= 3:
            found.extend(reader.bucket(f"{prefix}/short", lower, GRAM_BUCKETS, []))
        else:
            candidates = reader.bucket(f"{prefix}/grams", lower[:3], GRAM_BUCKETS, [])
            matches = [(name, ids) for name, ids in candidates if lower in name]
            matches.sort(key=lambda entry: entry[0] != lower)
            ids = [i for _, entry in matches for i in entry]
            found.extend(row_at(i) for i in ids[:LIMIT + 1])
    return [dict(zip(FIELDS, row)) for row in
            list({row[0]: row for row in found}.values())[:LIMIT]]
