# -*- coding: utf-8 -*-
"""La todo se vide toute seule (1.4.1) : fini rangé, immobile endormi, plafond."""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))
import todo_vivante as tv  # noqa: E402

J0 = datetime.date(2026, 12, 1)
J13, J14 = J0 + datetime.timedelta(13), J0 + datetime.timedelta(14)

TODO = """# À faire

## Parcours — En cours

- [x] 1. Fait — sortie : a
- [>] 2. Étape — sortie : b

## Parcours — Laissé

- [x] 1. Fait — sortie : c
- [ ] 2. Jamais repris — sortie : d

## Ensuite

- [ ] **Vieille** tâche
      avec sa suite
- [ ] @user **Une question ? oui / non**
- [ ] Rejouée ?constat par la fin de tour
- [>] Commencée
- [x] Finie
"""


class Base(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="todo-vivante-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.a = os.path.join(self.d, "agent")
        self.mind = os.path.join(self.a, "brain", "mind")
        os.makedirs(self.mind)
        self.todo = os.path.join(self.mind, "todo.md")
        avant = os.environ.get("CLAUDE_PLUGIN_DATA")
        os.environ["CLAUDE_PLUGIN_DATA"] = os.path.join(self.d, "data")
        self.addCleanup(lambda: os.environ.pop("CLAUDE_PLUGIN_DATA", None) if avant is None
                        else os.environ.__setitem__("CLAUDE_PLUGIN_DATA", avant))

    def ecris(self, t):
        with open(self.todo, "w", encoding="utf-8", newline="") as f:
            f.write(t)

    def lis(self, nom="todo.md"):
        p = os.path.join(self.mind, nom)
        if not os.path.exists(p):
            return ""
        with open(p, encoding="utf-8", newline="") as f:
            return f.read()


class Ouverture(Base):

    def jours(self, *n):
        for k in n:
            tv.tient(self.todo, J0 + datetime.timedelta(k))

    def test_une_absence_n_endort_rien(self):
        self.ecris("- [ ] a\n")
        self.jours(0, 0, 0, 0, 0, 0)
        self.assertIsNone(tv.tient(self.todo, J0 + datetime.timedelta(40)), "deux jours d'ouverture")
        self.jours(41, 42)
        self.assertIn("- [ ] a", self.lis())
        self.jours(43)
        self.assertNotIn("- [ ] a", self.lis(), "cinquième jour d'ouverture")

    def test_le_fini_part_tout_de_suite_l_immobile_a_quatorze_jours(self):
        self.ecris(TODO)
        self.assertIn("1 finie(s)", tv.tient(self.todo, J0))
        self.assertIn("- [x] Finie", self.lis("todo-fait.md"))
        self.assertNotIn("Finie", self.lis())
        self.jours(1, 2, 3)
        self.assertIsNone(tv.tient(self.todo, J13), "treize jours : rien ne dort")
        self.assertEqual(self.lis(tv.NOM), "")
        mot = tv.tient(self.todo, J14)
        self.assertIn("2 sans mouvement", mot)
        dort, reste = self.lis(tv.NOM), self.lis()
        self.assertIn("- [ ] **Vieille** tâche\n      avec sa suite", dort)
        self.assertIn("## Parcours — Laissé\n\n- [x] 1. Fait — sortie : c\n- [ ] 2. Jamais repris", dort,
                      "un chantier dort d'un bloc, avec ses étapes faites")
        for garde in ("## Parcours — En cours", "2. Étape", "@user", "?constat", "- [>] Commencée"):
            self.assertIn(garde, reste)
        for parti in ("Vieille", "Laissé"):
            self.assertNotIn(parti, reste)

    def test_rien_ne_se_perd(self):
        self.ecris(TODO)
        self.jours(0, 1, 2, 3, 14)
        self.assertIn("Vieille", self.lis(tv.NOM))
        tout = self.lis() + self.lis("todo-fait.md") + self.lis(tv.NOM)
        for l in TODO.split("\n"):
            self.assertIn(l, tout)

    def test_une_tache_libre_endormie_ne_rejoint_pas_un_chantier(self):
        self.ecris(TODO)
        self.jours(0, 1, 2, 3, 14)
        l = self.lis(tv.NOM).split("\n")
        chantier = "\n".join("\n".join(l[a:b]) for a, b in tv.parcours.sections_parcours(l))
        self.assertIn("Jamais repris", chantier)
        self.assertNotIn("Vieille", chantier)

    def test_changer_la_tache_la_reveille_la_deplacer_non(self):
        self.ecris("- [ ] a\n- [ ] b\n")
        self.jours(0, 1, 2)
        self.ecris("- [ ] b\n- [ ] a, précisée\n")
        tv.tient(self.todo, J13)
        tv.tient(self.todo, J14)
        self.assertEqual(self.lis().strip(), "- [ ] a, précisée")
        self.assertIn("- [ ] b", self.lis(tv.NOM))

    def test_une_tache_remise_repart_pour_quatorze_jours(self):
        self.ecris("- [ ] a\n")
        self.jours(0, 1, 2, 3, 14)
        self.assertNotIn("- [ ] a", self.lis())
        self.ecris("- [ ] a\n")
        self.assertIsNone(tv.tient(self.todo, J14))
        self.assertIn("- [ ] a", self.lis())

    def test_les_archives_s_ajoutent_et_les_fins_de_ligne_restent(self):
        self.ecris("- [x] un\r\n- [ ] reste\r\n")
        tv.tient(self.todo, J0)
        self.ecris("- [x] deux\r\n- [ ] reste\r\n")
        tv.tient(self.todo, J0)
        fait = self.lis("todo-fait.md")
        self.assertIn("- [x] un\r\n", fait)
        self.assertIn("- [x] deux\r\n", fait)
        self.assertNotIn("\n", (fait + self.lis()).replace("\r\n", ""))

    def test_un_releve_illisible_ne_fait_rien_dormir(self):
        self.ecris("- [ ] a\n")
        self.jours(0, 1, 2, 3)
        with open(tv._releve(self.todo), "w") as f:
            f.write("{abîmé")
        self.assertIsNone(tv.tient(self.todo, J14))
        self.assertIn("- [ ] a", self.lis())


class Plafond(Base):

    def liste(self, n):
        return "".join("- [ ] tâche %d\n" % i for i in range(n))

    def test_un_chantier_compte_pour_une(self):
        self.assertEqual(tv.ouvertes(TODO), 6)

    def test_au_dela_de_quinze_et_en_hausse_seulement(self):
        self.ecris(self.liste(15))
        tv.tient(self.todo, J0)
        self.assertIsNone(tv.trop(self.todo, self.liste(15)))
        self.assertEqual(tv.trop(self.todo, self.liste(16)), (16, 15))
        self.assertIsNone(tv.trop(self.todo, self.liste(16)), "le même excès n'est dit qu'une fois")
        self.assertEqual(tv.trop(self.todo, self.liste(17)), (17, 16))

    def test_une_liste_deja_longue_ne_renvoie_que_si_elle_grandit(self):
        self.assertIsNone(tv.trop(self.todo, self.liste(100)), "jamais relevée")
        self.assertIsNone(tv.trop(self.todo, self.liste(90)), "elle baisse")
        self.assertEqual(tv.trop(self.todo, self.liste(91)), (91, 90))


class Crochets(Base):
    """Par les vraies commandes, là où l'agent les reçoit."""

    def joue(self, commande, **charge):
        r = subprocess.run([sys.executable, os.path.join(ICI, "..", "py", "main.py"), commande],
                           cwd=self.a, capture_output=True, input=json.dumps(charge).encode(),
                           env=dict(os.environ, PYTHONUTF8="1", CLAUDE_PROJECT_DIR=self.a))
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.mind, "state.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2026-12-01\nsante: vert\njalon: x\n---\n")
        os.makedirs(os.path.join(self.a, "brain", "fact"))
        with open(os.path.join(self.a, "brain", "fact", "base.md"), "w", encoding="utf-8") as f:
            f.write("---\ncap: essai\n---\n")
        subprocess.run(["git", "init", "-q", self.a], check=True, capture_output=True)

    def test_l_ouverture_range_et_le_dit_pas_un_resume(self):
        self.ecris("- [x] Finie\n- [ ] Reste\n")
        self.joue("briefing", hook_event_name="SessionStart", source="compact", session_id="s")
        self.assertIn("Finie", self.lis(), "au milieu d'un tour, rien ne bouge")
        _, dit = self.joue("briefing", hook_event_name="SessionStart", source="startup", session_id="s")
        self.assertIn("todo rangée à l'ouverture", dit)
        self.assertNotIn("Finie", self.lis())
        self.assertIn("Finie", self.lis("todo-fait.md"))

    def test_la_fin_de_tour_renvoie_une_liste_qui_deborde(self):
        une = lambda n: "".join("- [ ] tâche %d\n" % i for i in range(n))
        self.ecris(une(15))
        self.joue("briefing", hook_event_name="SessionStart", source="startup", session_id="s")
        code, dit = self.joue("attente", hook_event_name="Stop", session_id="s")
        self.assertNotIn("tâches ouvertes", dit)
        self.ecris(une(16))
        code, dit = self.joue("attente", hook_event_name="Stop", session_id="s")
        self.assertEqual(code, 2, dit)
        self.assertIn("16 tâches ouvertes, 15 au plus", dit)
        code, dit = self.joue("attente", hook_event_name="Stop", session_id="s")
        self.assertNotIn("tâches ouvertes", dit, "une fois par hausse")


if __name__ == "__main__":
    unittest.main()
