"""
Tests de DarjaDialectParserSkill (Rôle 4), sans réseau : règles seules, puis LLM simulé.

Lancement depuis la racine du dépôt :
    python -m unittest agent.skills.test_darja_parser -v
"""
import unittest

from agent.skills.darja_parser import parse_darja

KEYS = {"intent", "governorate", "node_code", "urgent", "time_hint", "matched", "confidence", "method"}


class ArabiziTests(unittest.TestCase):
    def test_shift_pumps_in_arabizi(self):
        r = parse_darja("ya khouya fi Tozeur el pompe t9ass el courant fil lil, 7arrakha lil 9ayla")
        self.assertEqual(set(r), KEYS)
        self.assertEqual((r["intent"], r["governorate"], r["time_hint"]), ("SHIFT_PUMPS", "TOZEUR", "SOLAR_WINDOW"))
        self.assertEqual(r["method"], "rules")

    def test_status_query_and_urgency(self):
        r = parse_darja("chnowa el wadh3iya fi Sfax tawa ?")
        self.assertEqual((r["intent"], r["governorate"], r["urgent"]), ("STATUS_QUERY", "SFAX", True))

    def test_node_code_gives_the_governorate(self):
        r = parse_darja("TAT 1 el kahraba ta7, 3ajel")
        self.assertEqual((r["intent"], r["governorate"], r["node_code"]), ("OVERLOAD_ALERT", "TATAOUINE", "TAT-001"))

    def test_local_spelling_of_kebili(self):
        r = parse_darja("el motour mta3 gbeli ma ye5demch")
        self.assertEqual((r["intent"], r["governorate"]), ("OVERLOAD_ALERT", "KEBILI"))


class ArabicAndFrenchTests(unittest.TestCase):
    def test_arabic_script(self):
        r = parse_darja("في توزر الضو يقص في الليل، عاجل")
        self.assertEqual((r["intent"], r["governorate"], r["urgent"], r["time_hint"]),
                         ("OVERLOAD_ALERT", "TOZEUR", True, "EVENING"))

    def test_french_with_accents(self):
        r = parse_darja("Décaler la pompe TOZ-002 vers midi svp")
        self.assertEqual((r["intent"], r["node_code"]), ("SHIFT_PUMPS", "TOZ-002"))


class UnknownAndLlmTests(unittest.TestCase):
    def test_greeting_is_unknown(self):
        r = parse_darja("aslema")
        self.assertEqual((r["intent"], r["governorate"], r["confidence"]), ("UNKNOWN", None, 0.0))

    def test_empty_command_is_refused(self):
        with self.assertRaises(ValueError):
            parse_darja("   ")

    def test_llm_completes_only_with_allowed_values(self):
        llm = lambda system, user, max_tokens: '{"intent": "STATUS_QUERY", "governorate": "TOZEUR"}'
        r = parse_darja("kifeh el 7al 3andkom fi jjerid", llm=llm)
        self.assertEqual((r["intent"], r["governorate"], r["method"]), ("STATUS_QUERY", "TOZEUR", "rules+llm"))

    def test_llm_cannot_invent_values(self):
        llm = lambda system, user, max_tokens: '{"intent": "DELETE_DATABASE", "governorate": "PARIS"}'
        r = parse_darja("aslema", llm=llm)
        self.assertEqual((r["intent"], r["governorate"], r["method"]), ("UNKNOWN", None, "rules"))

    def test_llm_not_called_when_rules_are_enough(self):
        def llm(*args):
            raise AssertionError("le LLM ne doit pas être appelé")
        self.assertEqual(parse_darja("7arrek el pompe fi Sfax lil 9ayla", llm=llm)["intent"], "SHIFT_PUMPS")


if __name__ == "__main__":
    unittest.main()
