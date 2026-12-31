# -*- coding: utf-8 -*-
"""La recherche large : elle affiche aussi les lignes d'un fichier de secrets.
Aucun faux secret ici : des fichiers au NOM protégé, un mot témoin dedans."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import coffre  # noqa: E402
import recherche  # noqa: E402

NOM = "client_secret_essai.json"


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="recherche-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        subprocess.run(["git", "init", "-q"], cwd=self.d, check=True)
        self.pose("src/a.txt", "banane\n")
        self.pose("conf/" + NOM, "fruit banane\nautre ligne\n")

    def pose(self, nom, texte):
        f = os.path.join(self.d, *nom.split("/"))
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            h.write(texte)

    def crochet(self, outil, ti):
        """Par le vrai crochet, jamais le jugement seul : la 1.6.0 jugeait bien et
        n'était pas appelée."""
        charge = json.dumps({"hook_event_name": "PreToolUse", "tool_name": outil, "cwd": self.d,
                             "tool_input": ti})
        s = io.StringIO()
        with redirect_stdout(s):
            coffre.main(charge)
        if not s.getvalue():
            return None
        return json.loads(s.getvalue())["hookSpecificOutput"]["permissionDecisionReason"]

    def outil(self, **ti):
        ti.setdefault("output_mode", "content")
        return self.crochet("Grep", ti)

    def cmd(self, c):
        return self.crochet("Bash", {"command": c})


class Outil(Base):
    def test_la_recherche_qui_montrerait_un_secret_est_refusee(self):
        for ti in ({}, {"path": self.d}, {"path": "conf"}, {"path": "."}, {"glob": "*.json"},
                   {"glob": "*.{ts,json}"}, {"glob": "!*.md"}):
            r = self.outil(pattern="banane", **ti)
            self.assertIsNotNone(r, ti)
            self.assertIn(NOM, r)
            self.assertNotIn("fruit", r, "le motif du refus ne montre pas la ligne")
        self.assertIsNotNone(self.outil(pattern="BANANE", **{"-i": True}))
        self.assertIsNotNone(self.outil(pattern="(", ), "motif illisible : on refuse")

    def test_le_reste_passe(self):
        for ti in ({"pattern": "absent"}, {"pattern": "BANANE"}, {"pattern": "banane", "path": "src"},
                   {"pattern": "banane", "glob": "!" + NOM}, {"pattern": "banane", "glob": "*.ts"},
                   {"pattern": "banane", "type": "py"}, {"pattern": "banane", "output_mode": "count"},
                   {"pattern": "banane", "output_mode": "files_with_matches"},
                   {"pattern": "banane", "path": "nulle-part"}):
            self.assertIsNone(self.outil(**ti), ti)

    def test_ce_que_git_ignore_n_est_pas_fouille(self):
        self.pose(".gitignore", "conf/\n")
        self.assertIsNone(self.outil(pattern="banane"))

    def test_un_grand_dossier_ne_retient_pas_l_agent(self):
        for i in range(60):
            for j in range(20):
                self.pose("gros/%d/%d.txt" % (i, j), "x")
        t = time.monotonic()
        self.assertIsNone(self.outil(pattern="absent"))
        self.assertLess(time.monotonic() - t, recherche.DUREE + 2)


class ToutLeCoffre(Base):
    """Chaque nom de la liste, par le crochet, commande et lecture."""

    def test_aucun_nom_protege_n_echappe_au_crochet(self):
        noms = sorted(coffre.NOMS_SECRETS) + ["x" + s for s in coffre.SUFFIXES_SECRETS] + [
            ".env", ".env.local", "id_rsa", "id_ed25519", NOM, ".aws/credentials", ".ssh/cle",
            ".service/token", "opencode/opencode.db"]
        for n in noms:
            self.assertIsNotNone(self.crochet("Read", {"file_path": n}), n)
            self.assertIsNotNone(self.cmd("cat " + n), n)
        for n in ("a.txt", ".env.example", "id_rsa.pub", "src/token.ts"):
            self.assertIsNone(self.crochet("Read", {"file_path": n}), n)
            self.assertIsNone(self.cmd("cat " + n), n)

    def test_par_la_garde_des_commandes_dans_les_deux_shells(self):
        import garde_commande
        for outil, c in (("Bash", "grep -r banane ."), ("Bash", "cat cle.pem"),
                         ("PowerShell", "Get-Content cle.pem"), ("PowerShell", "grep -r banane .")):
            sorti, _ = garde_commande.juge(json.dumps({
                "hook_event_name": "PreToolUse", "tool_name": outil, "cwd": self.d,
                "tool_input": {"command": c}}))
            self.assertIn("deny", sorti, (outil, c))


class Commandes(Base):
    def test_refusees(self):
        for c in ("grep -r banane .", "grep -rn banane", "grep -rin BANANE .", "grep -rE 'ban(ane)' .",
                  r"grep -r 'kiwi\|banane' .", "grep -r -A 3 banane conf", "grep -rA3 -e banane .",
                  "grep -rF banane . | head -5", "grep -rv absent .", "rg banane", "rg -n banane conf",
                  "rg -g '*.json' banane", "cd . && grep -r banane .",
                  "bash -c 'grep -r banane .'", "grep -r --include='*.json' banane ."):
            self.assertIsNotNone(self.cmd(c), c)

    def test_permises(self):
        for c in ("grep -r absent .", "grep -rl banane .", "grep -rc banane .", "grep -r banane src",
                  "grep banane src/a.txt", "grep -r banane . --exclude=" + NOM,
                  "grep -r --exclude-dir=conf banane .", "grep -r --include='*.ts' banane .",
                  "grep -r 'kiwi|banane' .", "rg -l banane", "rg -t py banane", "rg --files",
                  "rg -g '!%s' banane" % NOM, "grep -r banane . | wc -l", "grep -r banane . > /tmp/x",
                  "git grep banane"):
            self.assertIsNone(self.cmd(c), c)

    def test_ignores_et_caches_selon_l_outil(self):
        self.pose(".gitignore", "conf/\n")
        self.assertIsNone(self.cmd("rg banane"))
        self.assertIsNotNone(self.cmd("rg --no-ignore banane"))
        self.assertIsNotNone(self.cmd("rg -uu banane"))
        self.assertIsNotNone(self.cmd("grep -r banane ."), "grep ne connaît pas .gitignore")
        os.remove(os.path.join(self.d, ".gitignore"))
        shutil.rmtree(os.path.join(self.d, "conf"))
        self.pose(".depot-secrets/x.txt", "banane")
        self.assertIsNone(self.cmd("rg banane"))
        self.assertIsNotNone(self.cmd("rg --hidden banane"))

    def test_git_grep_ne_lit_que_les_fichiers_suivis(self):
        subprocess.run(["git", "add", "-A"], cwd=self.d, check=True, stderr=subprocess.DEVNULL)
        self.assertIsNotNone(self.cmd("git grep banane"))
        self.assertIsNone(self.cmd("git grep -l banane"))
        self.assertIsNone(self.cmd("git grep banane -- ':!conf/%s'" % NOM))


if __name__ == "__main__":
    unittest.main()
