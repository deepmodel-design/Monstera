"""New leagues use equal virtual capital; archived journals remain immutable."""
import unittest
from decimal import Decimal as D
from tempfile import TemporaryDirectory
from monstera.runner import (Book, League, CAPITAL, DEFAULT_LEAGUE_CAPITAL,
                              competition_ranks, checked_capital, PROFILES, config)

class CapitalAndRanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root=TemporaryDirectory()
        cls.league=League(cls.root.name)
        cls.before=cls.league.status()
        cls.league.tick()
        cls.league.tick()
        cls.after=cls.league.status()

    @classmethod
    def tearDownClass(cls):cls.root.cleanup()

    def test_new_default_is_five_crore_equal(self):
        self.assertEqual(self.before["virtual_capital"], "50000000")
        self.assertEqual({p["initial"] for p in self.before["profiles"]}, {"50000000"})
        self.assertEqual({p["value"] for p in self.before["profiles"]}, {"50000000"})
        self.assertTrue(all(p["profit_rank"] is None for p in self.before["profiles"]))
        self.assertEqual(self.after["completed"],2)
        self.assertEqual({p["initial"] for p in self.after["profiles"]}, {"50000000"})
        for p in self.after["profiles"]:
            self.assertEqual(D(p["net_profit"]),D(p["value"])-D("50000000"))
            self.assertIsNone(config(self.league.capital).actual_capital)
            if p["profile"]=="vidura":self.assertIsNone(p["profit_rank"])
            else:self.assertEqual(D(p["value"]),D(p["cash"])+sum(D(x["value"]) for x in p["open_positions"]))

    def test_capital_seal_reopen_mismatch(self):
        recovered=League(self.root.name)
        self.assertEqual(recovered.status()["profiles"],self.after["profiles"])
        with self.assertRaisesRegex(ValueError,"capital mismatch"):
            League(self.root.name, CAPITAL)
        self.assertEqual(League(self.root.name).status()["profiles"],self.after["profiles"])

    def test_custom_and_legacy_recovery(self):
        for capital in (CAPITAL,D("37500000")):
            with self.subTest(capital=capital),TemporaryDirectory() as d:
                l=League(d,capital)
                l.tick()
                book=l.history("bheema",1)["result"]["state"]
                self.assertEqual(League(d).capital,capital)
                self.assertEqual(League(d).history("bheema",1)["result"]["state"],book)
                self.assertEqual({D(p["initial"]) for p in League(d).status()["profiles"]},{capital})

    def test_new_book_initial_bases(self):
        b=Book.load("bheema",capital=DEFAULT_LEAGUE_CAPITAL)
        self.assertEqual(b.nav,DEFAULT_LEAGUE_CAPITAL)
        for x in (b.cash,b.peak,b.day_base,b.week_base):self.assertEqual(x,DEFAULT_LEAGUE_CAPITAL)
        self.assertEqual(Book.load("bheema",b.to_json(),DEFAULT_LEAGUE_CAPITAL).cash,b.cash)

    def test_invalid_capital(self):
        for c in ("NaN","Infinity",-1,0,True,"abc","12.50","1e20"):
            with self.subTest(c=c),self.assertRaises(ValueError):checked_capital(c)

    def test_net_profit_rank_ties_and_benchmark_exclusion(self):
        rows=[{"profile":p,"value":v,"initial":"100","max_drawdown":d}
              for p,v,d in zip(PROFILES,("120","120","150","110","200"),("0.01","0.05","0.18","0.01","0"))]
        result=competition_ranks(rows,1)
        self.assertEqual([x["profit_rank"] for x in result],[1,1,None,3,None])
        self.assertEqual(result[2]["competition_status"],"drawdown_limit_reached")
        self.assertEqual(result[4]["competition_status"],"benchmark")
        self.assertEqual(result[4]["net_profit"],"100")

if __name__=="__main__":unittest.main()
