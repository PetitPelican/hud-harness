"""Une conversation neuve par chantier : chaque cas avec son témoin négatif."""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "py"))
import neuf  # noqa: E402

OUVERT = "## Parcours — paiement\n- [x] a\n- [ ] b\n"
FINI = "## Parcours — paiement\n- [x] a\n- [x] b\n"


def humain(u, texte="fais ça"):
    return {"type": "user", "uuid": u, "message": {"content": texte}}


def reponse(u, choix, entete=neuf.ENTETE):
    return {"type": "user", "uuid": u,
            "message": {"content": [{"type": "tool_result", "content": "ok"}]},
            "toolUseResult": {"questions": [{"header": entete, "question": "Q ?"}],
                              "answers": {"Q ?": choix}}}


class Neuf(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = t.name
        self.agent = os.path.join(self.d, "Agent")
        os.makedirs(self.agent)
        p = mock.patch.object(neuf.socle, "maison", return_value=self.d)
        p.start()
        self.addCleanup(p.stop)
        os.makedirs(os.path.join(self.d, ".claude"))
        self.pilotes([self.agent])
        self.lances = []

    def pilotes(self, liste):
        with open(os.path.join(self.d, ".claude", "harnais-neuf-pilotes"), "w") as f:
            f.write("\n".join(liste) + "\n")

    def journal(self, *entrees):
        p = os.path.join(self.d, "s.jsonl")
        with open(p, "w") as f:
            f.write("".join(json.dumps(e) + "\n" for e in entrees))
        return p

    def garde(self, todo, *entrees):
        return neuf.garde(self.agent, todo, "s1", self.journal(*entrees), self.d,
                          lanceur=lambda *a: self.lances.append(a))

    def test_demande_une_fois_a_la_fermeture(self):
        self.assertIsNone(self.garde(OUVERT, humain("1")))
        dit = self.garde(FINI, humain("2"))
        self.assertIn("paiement", dit)
        self.assertIn("harnais passation", dit)
        self.assertIn("Motif → périmètre", dit, "sans motif, la garde des questions la refuse")
        self.assertIsNone(self.garde(FINI, humain("3")))
        self.assertEqual(self.lances, [])

    def test_section_rangee_vaut_fermeture(self):
        self.garde(OUVERT, humain("1"))
        self.assertIn("paiement", self.garde("# todo\n", humain("2")))

    def test_jamais_vu_ouvert_ne_demande_rien(self):
        self.assertIsNone(self.garde(FINI, humain("1")))
        self.assertIsNone(self.garde("# todo\n", humain("2")))

    def test_hors_pilote_rien(self):
        self.pilotes(["/ailleurs"])
        self.garde(OUVERT, humain("1"))
        self.assertIsNone(self.garde(FINI, humain("2")))
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI))
        self.assertEqual(self.lances, [])

    def test_oui_lance_une_seule_fois(self):
        for _ in range(2):
            self.garde(FINI, humain("1"), reponse("2", neuf.OUI))
        self.assertEqual(len(self.lances), 1)

    def test_non_autre_question_ou_tour_passe_ne_lancent_rien(self):
        self.garde(FINI, humain("1"), reponse("2", neuf.NON))
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI, "Autre"))
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI), humain("3"))
        self.garde(FINI, humain("1", neuf.OUI))
        self.assertEqual(self.lances, [])

    def test_un_message_arrive_pendant_le_tour_annule_le_oui(self):
        def file(mode):
            return {"type": "attachment", "uuid": "3",
                    "attachment": {"type": "queued_command", "commandMode": mode}}
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI), file("prompt"))
        self.assertEqual(self.lances, [])
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI), file("task-notification"))
        self.assertEqual(len(self.lances), 1)

    def test_renvoi_de_garde_n_ouvre_pas_un_tour(self):
        self.garde(FINI, humain("1"), reponse("2", neuf.OUI),
                   humain("3", "Stop hook feedback:\nx"))
        self.assertEqual(len(self.lances), 1)

    def passe(self, etats, journal=None, apres=None, unique=True):
        chemin = journal or self.journal(humain("1"))
        frappes, suite = [], list(etats)

        def etat(_):
            if apres and len(suite) == 1:
                self.journal(humain("1"), humain("9"))
            s = suite.pop(0) if len(suite) > 1 else suite[0]
            return None if s is None else {"name": "Agent", "status": s}
        r = neuf.passe("s1", chemin, etat=etat, taper=lambda n: frappes.append(n) or 0,
                       dors=lambda _: None, delai=30, pas=3, unique=lambda _: unique)
        return r, frappes

    def test_tape_au_repos_seulement(self):
        self.assertEqual(self.passe(["busy", "shell", "idle"]), ("tapé", ["Agent"]))
        self.assertEqual(self.passe(["busy"])[1], [])
        self.assertEqual(self.passe(["shell"])[1], [])
        self.assertEqual(self.passe([None])[1], [])

    def test_ne_tape_pas_sans_cible_unique(self):
        self.assertEqual(self.passe(["idle"], unique=False)[1], [])

    def test_une_homonyme_vivante_ou_pas_de_panneau_interdit(self):
        d = os.path.join(self.d, ".claude", "sessions")
        os.makedirs(d)

        def pose(n, sid, pid):
            with open(os.path.join(d, n), "w") as f:
                json.dump({"name": "Agent", "sessionId": sid, "pid": pid}, f)
        moi = {"name": "Agent", "sessionId": "s1", "tmux": "a:@1.%1"}
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": ""}):
            pose("1.json", "s1", os.getpid())
            pose("2.json", "mort", 2 ** 22 + 7)
            self.assertTrue(neuf.seule(moi))
            self.assertFalse(neuf.seule(dict(moi, tmux=None)))
            pose("3.json", "s2", os.getpid())
            self.assertFalse(neuf.seule(moi))

    def test_un_message_arrive_fait_abandonner(self):
        r, f = self.passe(["busy", "idle"], apres=True)
        self.assertEqual(f, [])
        self.assertIn("message", r)


if __name__ == "__main__":
    unittest.main()
