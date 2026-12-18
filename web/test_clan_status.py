import unittest

import duckdb

from .public_views import clan_status_rows


class TestClanStatus(unittest.TestCase):
    def test_only_a_snapshot_with_normal_wars_in_the_window_can_show_recovered(self):
        with duckdb.connect() as con:
            con.execute("create table dim_clan as select 1 id_clan, '#2PY' clan_tag")
            con.execute("""
                create table fct_war_results as
                select 1 id_clan, 'cwl' war_type, date '2026-10-01' month_start_date
                union all select 1, 'normal', date '2026-08-01'
            """)
            self.assertEqual(list(clan_status_rows(con)), [])  # Old snapshot.
            con.execute("""
                create table clan_tracking_status as select '#2PY' clan_tag, 'ACTIVE' tracking_status;
                create table clan_recovery_status as
                select '#2PY' clan_tag, 'recovered' recovery_status,
                    '2026-09' months_from, '2026-11' months_to, 'private fixture' error_message
            """)
            result = dict(clan_status_rows(con))
            self.assertEqual(result["clan-tracking"], [("#2PY", {"status": "ACTIVE"})])
            self.assertEqual(result["clan-recovery"], [("#2PY", {
                "status": "no_published_wars", "months_from": "2026-09", "months_to": "2026-11",
            })])
            con.execute("insert into fct_war_results values (1, 'normal', date '2026-10-01')")
            self.assertEqual(dict(clan_status_rows(con))["clan-recovery"][0][1]["status"], "recovered")
