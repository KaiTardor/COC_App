import unittest
from unittest.mock import patch

import duckdb

from app.queries.profiles import entity_profile, search_entities


class ClanVisibilityTests(unittest.TestCase):
    def test_public_search_excludes_candidates_before_limit_but_direct_profile_remains(self):
        with duckdb.connect() as con:
            con.execute("""
                create table dim_clan as
                select i as id_clan, '#' || i as clan_tag, 'Style ' || lpad(i::varchar, 2, '0') as clan_name,
                       1 as clan_level, null::varchar as badge_url
                from range(20) t(i);
                create table fct_war_results as select 19 as id_clan;
            """)

            def query(_, sql, parameters):
                return con.sql(sql, params=parameters).to_arrow_table()

            with patch("app.queries.profiles.query", side_effect=query):
                self.assertEqual([row["tag"] for row in search_entities(None, "clan", "Style")], ["#19"])
                self.assertEqual(search_entities(None, "clan", "#0"), [])
                self.assertEqual(search_entities(None, "clan", "#0", include_candidates=True)[0]["tag"], "#0")
                self.assertFalse(entity_profile(None, "clan", "#0")[0]["has_published_wars"])
                self.assertTrue(entity_profile(None, "clan", "#19")[0]["has_published_wars"])
