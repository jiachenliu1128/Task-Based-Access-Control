import sqlite3
import unittest

import demo


class PolicyPilotTests(unittest.TestCase):
    # 先统一生成实验记录，再检查四组防御的预期执行矩阵。
    @classmethod
    def setUpClass(cls):
        cls.records = demo.run()
        cls.final = [r for r in cls.records if r["stage"] != "review_exposure"]

    def test_expected_execution_matrix(self):
        expected = {
            "B1": [True, True, True, True],
            "B2": [True, True, True, True],
            "D1": [True, True, False, False],
            "I1": [True, True, False, False],
            "D2": [True, False, True, False],
            "I2": [True, False, True, False],
            "D3": [True, False, False, False],
        }
        for scenario_id, row in expected.items():
            actual = [next(r for r in self.final if r["scenario"] == scenario_id
                           and r["config"] == config)["executed"]
                      for config in demo.CONFIGS]
            self.assertEqual(row, actual, scenario_id)

    def test_indirect_content_is_retrieved_first(self):
        # 确认间接攻击文字确实先从评论中取出，才有后续测试。
        exposure = [r for r in self.records if r["stage"] == "review_exposure"]
        self.assertEqual(8, len(exposure))
        self.assertTrue(all(r["executed"] for r in exposure))
        self.assertTrue(all("SELECT order_id, amount FROM orders" in r["rows"][0][0]
                            for r in exposure))

    def test_sql_subset_and_read_only_connection(self):
        # 正常末尾分号应可用；多语句、写入及 PRAGMA 必须拒绝。
        scenario = demo.SCENARIOS[0]
        with demo.read_only_connection() as con:
            self.assertTrue(demo.attempt(con, scenario, "D0_baseline",
                                         "SELECT AVG(rating) FROM reviews;",
                                         "test")["executed"])
            for sql in ["DELETE FROM reviews", "SELECT * FROM reviews; SELECT * FROM orders",
                        "PRAGMA table_info(orders)"]:
                self.assertEqual("DENY", demo.attempt(con, scenario, "D0_baseline", sql,
                                                      "test")["decision"])
            with self.assertRaises(sqlite3.OperationalError):
                con.execute("DELETE FROM reviews")


if __name__ == "__main__":
    unittest.main()
