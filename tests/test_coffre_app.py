# -*- coding: utf-8 -*-
"""`coffre-app` (1.3.0) : le dépôt de sauvegarde et le coffre de HUD hors d'atteinte des
agents — avis de sécurité du 27/12/2026, trou relevé par HUD le 28/12."""
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import coffre
import coffre_app
import consignes
import garde_commande


def charge(outil, **ti):
    return {"tool_name": outil, "tool_input": ti, "cwd": ti.pop("_cwd", None)}


class Base(unittest.TestCase):

    def setUp(self):
        self.maison = os.path.realpath(tempfile.mkdtemp(prefix="essai-coffre-app-"))
        self.env = {"USERPROFILE": self.maison, "HOME": self.maison}
        self.sauv = os.path.join(self.maison, ".agent-cockpit", "sauvegarde")
        p = mock.patch.dict(os.environ, self.env)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("COCKPIT_HOME", None)

    def refuse(self, d, env=None):
        m = coffre_app.juge(d, env)
        self.assertIsNotNone(m, d)
        self.assertTrue(m.startswith("coffre de l'application : "))
        return m

    def passe(self, d, env=None):
        self.assertIsNone(coffre_app.juge(d, env), d)


class Commandes(Base):

    def test_une_commande_git_dans_le_depot_de_sauvegarde_est_refusee(self):
        self.refuse(charge("Bash", command="cd ~/.agent-cockpit/sauvegarde/depot && git credential fill"))
        self.refuse(charge("Bash", command="git -C %s/depot log" % self.sauv.replace("\\", "/")))
        self.refuse(charge("PowerShell", command='git -C "$env:USERPROFILE\\.agent-cockpit\\sauvegarde\\depot" '
                                                 'push https://github.com/x/y.git'))
        self.refuse(charge("Bash", command='ls "$COCKPIT_HOME/sauvegarde"'))

    def test_l_assistant_d_identification_ne_se_lance_pas(self):
        m = self.refuse(charge("PowerShell", command="& C:\\x\\git-identifiant.ps1 get"))
        self.assertIn("git-identifiant", m)

    def test_le_coffre_de_hud_ne_se_lit_pas(self):
        for cmd in ("[Windows.Security.Credentials.PasswordVault]::new().RetrieveAll()",
                    "cmdkey /list:HUD*",
                    "security find-generic-password -s HUD/github-jeton -a hud -w",
                    "echo HUD/github-app"):
            self.refuse(charge("PowerShell" if "Vault" in cmd or "cmdkey" in cmd else "Bash", command=cmd))

    def test_un_dossier_de_donnees_deplace_par_cockpit_home_est_garde(self):
        ailleurs = os.path.join(self.maison, "donnees-hud")
        env = dict(self.env, COCKPIT_HOME=ailleurs)
        self.refuse(charge("Bash", command="cat %s/sauvegarde/github.json" % ailleurs.replace("\\", "/")), env)
        self.refuse(charge("Read", file_path=os.path.join(ailleurs, "sauvegarde", "depot", "x.md")), env)

    def test_temoins_le_reste_passe(self):
        for cmd in ("git status", "ls ~/.agent-cockpit/logs", "python py/main.py sauvegarde inventaire --json",
                    "cmdkey /list", "security find-generic-password -s autre-chose",
                    "grep -rn sauvegarde apps/daemon/src"):
            self.passe(charge("Bash", command=cmd))


class Fichiers(Base):

    def test_lire_chercher_ecrire_dans_le_dossier_de_sauvegarde_est_refuse(self):
        dedans = os.path.join(self.sauv, "depot", "atelier", "A", "CLAUDE.md")
        self.refuse(charge("Read", file_path=dedans))
        self.refuse(charge("Write", file_path=dedans, content="x"))
        self.refuse(charge("Edit", file_path=os.path.join(self.sauv, "github.json"), old_string="a", new_string="b"))
        self.refuse(charge("Grep", path=self.sauv, pattern="token"))
        self.refuse(charge("Read", file_path="depot/x.md", _cwd=self.sauv))

    def test_temoins_hors_du_dossier_rien(self):
        self.passe(charge("Read", file_path=os.path.join(self.maison, ".agent-cockpit", "reglages.json")))
        self.passe(charge("Write", file_path=os.path.join(self.maison, "projet", "sauvegarde", "x.md"), content="x"))
        self.passe(charge("Read", file_path=os.path.join(self.maison, ".agent-cockpit", "sauvegarde-ancienne.txt")))


class Branchements(Base):
    """La garde est jouée par les hooks déjà déclarés : commandes, lectures, écritures."""

    def sortie(self, fn, d):
        tampon = io.StringIO()
        with mock.patch.object(sys, "stdout", tampon):
            fn(json.dumps(d))
        return tampon.getvalue()

    def refus(self, texte):
        self.assertTrue(texte.strip(), "aucune décision")
        h = json.loads(texte)["hookSpecificOutput"]
        self.assertEqual(h["permissionDecision"], "deny")
        self.assertIn("coffre de l'application", h["permissionDecisionReason"])

    def test_par_la_garde_des_commandes_bash_et_powershell(self):
        for d in (charge("Bash", command="git -C ~/.agent-cockpit/sauvegarde/depot credential fill"),
                  charge("PowerShell", command="[Windows.Security.Credentials.PasswordVault]::new().RetrieveAll()")):
            sortie, code = garde_commande.juge(json.dumps(d))
            self.assertEqual(code, 0)
            self.refus(sortie)
        sortie, _ = garde_commande.juge(json.dumps(charge("Bash", command="git status")))
        self.assertEqual(sortie, "", "TÉMOIN")

    def test_par_le_garde_du_coffre_pour_les_lectures(self):
        self.refus(self.sortie(coffre.main, charge("Read", file_path=os.path.join(self.sauv, "depot", "a.md"))))

    def test_par_le_verrou_des_consignes_pour_les_ecritures(self):
        self.refus(self.sortie(consignes.main, charge("Write", file_path=os.path.join(self.sauv, "depot", "a.md"), content="x")))
        self.assertEqual(self.sortie(consignes.main, charge("Write", file_path=os.path.join(self.maison, "a.md"), content="x")), "")


if __name__ == "__main__":
    unittest.main()
