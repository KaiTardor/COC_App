import unittest

import duckdb

from web.equivalent import REFERENCE
from web.public_views import PEERS


class EquivalentTest(unittest.TestCase):
    def test_exact_cohorts_weight_by_own_mix_and_keep_measured_and_defender_samples_separate(self):
        with duckdb.connect() as con:
            con.execute("""
                create table dim_cwl_group as select * from (values (1, 10), (2, 20)) t(id_group, id_division);
                create table dim_player as select id as id_player, '#' || id as player_tag from range(1, 13) t(id);
                create table fct_war_attacks (
                    id_group int, month_start_date date, war_type varchar, attacker_th int, defender_th int,
                    id_attacker int, id_defender int, stars int, destruction_pct double
                );
                -- Two eligible offensive cohorts: the player has 6 and 2 attacks.
                insert into fct_war_attacks
                    select 1, '2026-03-01', 'cwl', 16, 16, 1, 8, 3, 100 from range(6)
                    union all select 2, '2026-03-01', 'cwl', 16, 16, 1, 8, 1, 50 from range(2)
                    union all select 1, '2026-03-01', 'cwl', 16, 16, id, 8, 0, 20 from range(2, 5) p(id), range(10)
                    union all select 2, '2026-03-01', 'cwl', 16, 16, id, 8, 3, null from range(2, 5) p(id), range(10)
                    -- Same THs but wrong season and format: neither can change March CWL.
                    union all select 1, '2026-04-01', 'cwl', 16, 16, id, 8, 3, 99 from range(2, 5) p(id), range(10)
                    union all select 1, '2026-03-01', 'normal', 16, 16, id, 8, 3, 99 from range(2, 5) p(id), range(10)
                    -- For defense the subject is #1 on the receiving side. Peer defenders are #9, #10, #11.
                    union all select 1, '2026-03-01', 'cwl', 17, 16, 8, 1, 0, 10 from range(5)
                    union all select 1, '2026-03-01', 'cwl', 17, 16, 8, id, 2, 70 from range(9, 12) p(id), range(10);
            """)
            cursor = con.execute(REFERENCE)
            fields = [column[0] for column in cursor.description]
            rows = {row["role"]: row for values in cursor.fetchall()
                    if (row := dict(zip(fields, values)))["player_tag"] == "#1"}
            attack, defense = rows["attack"], rows["defense"]
            self.assertEqual((attack["total"], attack["matched"], attack["peers"]), (8, 8, 60))
            self.assertEqual([attack[f"own_s{i}"] for i in range(4)], [0, 2, 0, 6])
            self.assertEqual([attack[f"peer_s{i}"] for i in range(4)], [6, 0, 0, 2])
            self.assertEqual((attack["measured_total"], attack["measured_matched"], attack["measured_peers"]), (8, 6, 30))
            self.assertAlmostEqual(attack["reference_damage"] / 6, 20)
            self.assertEqual((defense["matched"], defense["peers"], defense["opponent_th"]), (5, 30, 17))
            self.assertEqual(defense["own_s0"], 5)
            self.assertEqual(defense["peer_s2"], 5)
            self.assertAlmostEqual(defense["reference_damage"] / 5, 70)
            original = next(row for row in con.execute(PEERS).fetchall() if row[:3] == ("#1", "2026-03", "cwl"))
            self.assertEqual(original[3:], (8, 8, 60, 6, 2))
            self.assertEqual(con.execute(REFERENCE).fetchall(), con.execute(REFERENCE).fetchall())
