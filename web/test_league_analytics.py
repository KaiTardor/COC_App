import unittest

import duckdb

from web.public_views import LEAGUE_ATTACKS, LEAGUE_LINEUPS


class LeagueAnalyticsTest(unittest.TestCase):
    def test_scored_attacks_measured_attacks_and_usage_have_separate_denominators(self):
        with duckdb.connect() as con:
            con.execute("""
                create table dim_cwl_group as select 1 as id_group, 5 as id_division;
                create table dim_division as select 5 as id_division, '5' as division_id, 'Gold League I' as division_name;
                create table fct_war_attacks as select * from (values
                    (1, date '2026-03-01', 'cwl', 16, 15, 3, 100.0),
                    (1, date '2026-03-01', 'cwl', 16, 15, 0, null),
                    (1, date '2026-03-01', 'cwl', 16, 15, null, 50.0),
                    (1, date '2026-03-01', 'cwl', 16, null, 1, null),
                    (1, date '2026-03-01', 'normal', 16, 15, 3, 100.0),
                    (99, date '2026-03-01', 'cwl', 16, 15, 3, 100.0)
                ) t(id_group, month_start_date, war_type, attacker_th, defender_th, stars, destruction_pct);
                create table fct_war_player_participation as select * from (values
                    (1, date '2026-03-01', 'cwl', 16, 1, 2),
                    (1, date '2026-03-01', 'cwl', 16, 0, 2),
                    (1, date '2026-03-01', 'cwl', 16, null, 2),
                    (1, date '2026-03-01', 'cwl', null, 1, null),
                    (1, date '2026-03-01', 'normal', 16, 2, 2)
                ) t(id_group, month_start_date, war_type, town_hall_level, attacks_used, attacks_available)
            """)
            self.assertEqual(con.execute(LEAGUE_ATTACKS).fetchall(), [
                ("2026-03", "5", "Gold League I", 16, 15, 2, 1, 3, 2, 150.0),
                ("2026-03", "5", "Gold League I", 16, None, 1, 0, 1, 0, None),
            ])
            self.assertEqual(con.execute(LEAGUE_LINEUPS).fetchall(), [
                ("2026-03", "5", "Gold League I", 16, 3, 1, 4, 2),
                ("2026-03", "5", "Gold League I", None, 1, None, None, 0),
            ])
