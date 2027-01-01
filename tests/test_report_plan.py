# -*- coding: utf-8 -*-
"""Essais du report automatique des todos d'équipe vers `plan.md`."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, os.path.join(RACINE, "py"))
import report_plan as R  # noqa: E402

LANCEUR = os.path.join(RACINE, "bin", "harnais")


class TestExtractionTodo(unittest.TestCase):
    def test_formats_en_tete_et_controle_negatif(self):
        todo = "\n".join([
            "- [x] 6.24 Une tâche simple",
            "- [~] **N3.1** En cours / partiel (ne compte pas)",
            "- [x] !haut @user C12 : avec tags",
            "- [x] !moyen **PA.1** Audit pannes",
            "- [x] 4d Suffixe lettre",
            "- [x] 1.1 Numéro court",
            "- [ ] 2.2 Non marquée (ne compte pas)",
            "- [>] 2.3 En cours (ne compte pas)",
            "- [x] 30/12 Pas un numéro d'étape",
            "- [x] Un titre sans numéro en tête qui cite 9.9 plus loin",
        ])
        self.assertEqual(R.numeros_marques(todo), {"6.24", "C12", "PA.1", "4D", "1.1"})


class TestReportPlan(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.addCleanup(self.td.cleanup)
        self.agents = os.path.join(self.td.name, "agents")
        for nom in ("Eq QA", "Eq PO", "Eq IO", "Eq OPS"):
            os.makedirs(os.path.join(self.agents, nom), exist_ok=True)
        self.plan = os.path.join(self.agents, "Eq QA", "plan.md")

    def ecrit(self, agent, nom, contenu):
        with open(os.path.join(self.agents, agent, nom), "w", encoding="utf-8") as f:
            f.write(contenu)

    def lis_plan(self):
        with open(self.plan, encoding="utf-8") as f:
            return f.read()

    def test_regles_completes_et_controle_negatif(self):
        self.ecrit("Eq QA", "plan.md", "\n".join([
            "# Plan — Essai",
            "> maj : 2027-01-01 10:00",
            "",
            "## Étapes",
            "- [ ] 6.24 (IO) Une tâche faite par IO",
            "- [>] N3.1 (OPS) Une tâche en cours finie par OPS",
            "- [!] C12 (OPS) Blocage (ne doit jamais être effacé même si todo [x])",
            "- [ ] C13 (OPS) Tâche marquée [~] dans todo (ne doit pas bouger)",
            "- [x] 1.2 (OPS) Déjà vérifiée (ne doit jamais reculer)",
            "- [~] 1.3 (OPS) Déjà en attente (reste [~])",
            "- [ ] 1.14 (PO) Numéro voisin de 1.1 (contrôle négatif)",
            "- [ ] 1.1 (PO) Numéro court marqué par PO",
            "- [ ] 4d (OPS) Numéro avec suffixe lettre",
            "- [ ] 4.0 (OPS) Autre numéro",
            "- [ ] 2.11 (PO, IO) Étape à deux agents (seul PO a fini)",
            "- [ ] 3.2 (PO, IO) Étape à deux agents (les deux ont fini)",
            "- [ ] 5.5 (INCONNU) Agent absent",
            "",
        ]))
        self.ecrit("Eq IO", "todo.md", "\n".join([
            "- [x] **6.24** Fait et fusionné",
            "- [x] 3.2 Prêt pour QA",
            "- [~] 2.11 Partiel côté IO (ne suffit pas)",
            "- [x] 99.9 Numéro inconnu du plan",
        ]))
        self.ecrit("Eq PO", "todo.md", "\n".join([
            "- [x] !haut 1.1 Fait (ne doit PAS cocher 1.14)",
            "- [x] 2.11 Fait côté PO seulement",
            "- [x] 3.2 Fait côté PO aussi",
        ]))
        self.ecrit("Eq OPS", "todo.md", "\n".join([
            "- [x] N3.1 Fait",
            "- [x] C12 Marqué fait mais plan est [!]",
            "- [~] C13 Partiel (ne doit pas reporter)",
            "- [x] 1.2 Ne doit pas faire reculer [x]",
            "- [x] 4d Fait",
        ]))

        res = R.synchronise(os.path.join(self.agents, "Eq IO"), horodatage="2027-01-01 21:05")
        self.assertEqual(res, {self.plan: ["6.24", "N3.1", "1.1", "4d", "3.2"]})

        apres = self.lis_plan()
        self.assertIn("> maj : 2027-01-01 21:05", apres)
        # Passées à [~], jamais [x]
        self.assertIn("- [~] 6.24 (IO)", apres)
        self.assertIn("- [~] N3.1 (OPS)", apres)
        self.assertIn("- [~] 1.1 (PO)", apres)
        self.assertIn("- [~] 4d (OPS)", apres)
        self.assertIn("- [~] 3.2 (PO, IO)", apres)
        # Jamais reculé ni effacé un blocage [!]
        self.assertIn("- [!] C12 (OPS)", apres)
        self.assertIn("- [ ] C13 (OPS)", apres)
        self.assertIn("- [x] 1.2 (OPS)", apres)
        self.assertIn("- [~] 1.3 (OPS)", apres)
        # Contrôle négatif : 1.14 intact, 2.11 intact (IO seulement [~]), 5.5 intact
        self.assertIn("- [ ] 1.14 (PO)", apres)
        self.assertIn("- [ ] 2.11 (PO, IO)", apres)
        self.assertIn("- [ ] 5.5 (INCONNU)", apres)

        # Deuxième passage sans changement : rien à reporter, > maj inchangé
        res2 = R.synchronise(os.path.join(self.agents, "Eq IO"), horodatage="2027-01-01 22:00")
        self.assertEqual(res2, {})
        self.assertIn("> maj : 2027-01-01 21:05", self.lis_plan())

    def test_cli_et_lanceur(self):
        self.ecrit("Eq QA", "plan.md", "# Plan\n> maj : 2027-01-01 10:00\n\n- [ ] C12 (OPS) Test\n")
        self.ecrit("Eq OPS", "todo.md", "- [x] C12 Fait\n")
        o = subprocess.run(
            ["sh", LANCEUR, "report-plan", os.path.join(self.agents, "Eq OPS")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=20,
        )
        self.assertEqual(o.returncode, 0, o.stderr)
        self.assertIn(b"C12", o.stdout)
        self.assertIn("- [~] C12 (OPS)", self.lis_plan())


if __name__ == "__main__":
    unittest.main()
