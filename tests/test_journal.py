# -*- coding: utf-8 -*-
"""Port des `#[test]` de `harnais/src/journal.rs` (4 tests)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))

import journal
from journal import bloc, deja_journalise, est_un_commit, suffixe_agent


class Essais(unittest.TestCase):

    def test_ne_reagit_qu_a_un_commit(self):
        self.assertTrue(est_un_commit("git commit -m x"))
        self.assertTrue(est_un_commit("cd /tmp && git -c user.name=x commit -q -F -"))
        # TÉMOINS NÉGATIFS : tout le reste doit passer sans rien écrire.
        self.assertFalse(est_un_commit("git status"))
        self.assertFalse(est_un_commit("git push"))
        self.assertFalse(est_un_commit("commit"))
        self.assertFalse(est_un_commit(""))
        # ET SES FAUX POSITIFS, qui sont ceux de la version Python — MESURÉS,
        # pas supposés : le motif attrape aussi `git log … | grep commit`. Ils
        # sont sans effet parce que le garde suivant regarde HEAD : l'empreinte
        # est déjà journalisée, donc rien n'est écrit. Un test qui les
        # interdirait ferait DIVERGER le portage.
        self.assertTrue(est_un_commit("echo git et commit"), "faux positif partagé avec Python")
        self.assertTrue(est_un_commit("git log --format=%s | grep commit"))

    def test_l_empreinte_ferme_les_doublons(self):
        self.assertTrue(deja_journalise("## 10:00 · `abc1234` · main", "abc1234"))
        self.assertFalse(deja_journalise("## 10:00 · `abc1234` · main", "abc12"),
                         "un préfixe n'est PAS l'empreinte — sinon un commit en masquerait un autre")
        self.assertFalse(deja_journalise("", "abc1234"))
        self.assertFalse(deja_journalise("abc", "abc1234"), "journal plus court que l'empreinte")

    def test_le_suffixe_ne_bouge_qu_en_multi_agents(self):
        r = "/tmp/projet"
        self.assertEqual(suffixe_agent(r, None), "")
        self.assertEqual(suffixe_agent(r, "/tmp/projet"), "",
                         "mono-agent : le nom de fichier ne change pas")
        self.assertEqual(suffixe_agent(r, "/tmp/projet/agents/Projet PO"), "-Projet-PO")
        self.assertEqual(suffixe_agent(r, "/tmp/projet/autre/chose"), "")
        self.assertEqual(suffixe_agent(r, "/ailleurs"), "")

    def test_le_bloc_a_la_forme_attendue(self):
        f = ["f%d.rs" % i for i in range(45)]
        b = bloc("10:30", "abc1234", "main", True, "Un sujet", f, "Auteur")
        self.assertIn("## 10:30 · `abc1234` · main · réécriture (`--amend`)", b)
        self.assertIn("**Un sujet**", b)
        self.assertIn("- … et 5 autres fichiers", b, "le plafond de 40 mord")
        self.assertTrue(b.endswith("<!-- Auteur -->"))
        court = bloc("10:30", "abc1234", "main", False, "S", f[:2], "M")
        self.assertNotIn("réécriture", court)
        self.assertNotIn("autres fichiers", court)



class Equipe(unittest.TestCase):
    """v3 · l'agent se tient dans `agents/<nom>/` (la mémoire) et enregistre son code
    par `git -C code commit` : le journal suit le COMMIT, au nom de l'agent."""

    def test_le_journal_suit_le_commit_et_porte_le_nom_de_l_agent(self):
        import json
        import shutil
        import subprocess
        import tempfile
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        d = os.path.realpath(tempfile.mkdtemp(prefix="journal-equipe-"))
        self.addCleanup(shutil.rmtree, d, True)
        x = banc_equipe.construis(d)
        po = os.path.join(x, "agents", "PO")
        code = os.path.join(po, "code")
        with open(os.path.join(code, "apps", "app.ts"), "a") as h:
            h.write("// x\n")
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "du code"],
                       cwd=code, check=True)
        ici, avant = os.getcwd(), os.environ.get("CLAUDE_PROJECT_DIR")
        os.chdir(po)
        os.environ["CLAUDE_PROJECT_DIR"] = po
        try:
            journal.main(json.dumps({"tool_input": {"command": "git -C code commit -qam 'du code'"}}))
        finally:
            os.chdir(ici)
            if avant is None:
                del os.environ["CLAUDE_PROJECT_DIR"]
            else:
                os.environ["CLAUDE_PROJECT_DIR"] = avant
        logs = os.path.join(code, journal.DOSSIER)
        noms = os.listdir(logs)
        self.assertEqual(len(noms), 1, noms)
        self.assertTrue(noms[0].endswith("-PO.md"), noms)
        with open(os.path.join(logs, noms[0]), encoding="utf-8") as h:
            self.assertIn("du code", h.read())
        # TÉMOIN : rien n'a été écrit dans la mémoire.
        self.assertFalse(os.path.exists(os.path.join(po, journal.DOSSIER)))
        self.assertFalse(os.path.exists(os.path.join(x, journal.DOSSIER)))


class FichierEntier(unittest.TestCase):
    """Le fichier du jour, au caractère près, dans un vrai dépôt. Repris du contrôle à
    témoin figé `diff-journal.py`, retiré le 28/12/2026 : mêmes cas, même texte."""

    ENTREE = ("\n## HH:MM · `HASH` · main%s\n\n**Un sujet de commit**\n\n"
              "- `src/a.rs`\n- `src/b.rs`\n\n<!-- Alex Martin -->\n")
    ENTETE = ("# Journal — JOUR\n\nÉcrit par le hook `journal` à chaque commit. **Append-only** : "
              "on n'y réécrit rien, on n'y compresse rien.\n")

    @classmethod
    def setUpClass(cls):
        import shutil
        import tempfile
        cls.modele = os.path.realpath(tempfile.mkdtemp(prefix="journal-modele-"))
        cls.addClassCleanup(shutil.rmtree, cls.modele, True)
        for rel, texte in (("src/a.rs", "un\n"), ("src/b.rs", "deux\n"), (".logs/vieux.md", "x\n")):
            f = os.path.join(cls.modele, rel)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w", encoding="utf-8") as h:
                h.write(texte)
        cls.git(cls.modele, "init", "-q", "-b", "main")
        cls.git(cls.modele, "add", "-A")
        cls.git(cls.modele, "commit", "-q", "-m", "Un sujet de commit")

    def setUp(self):
        import shutil
        import tempfile
        bac = os.path.realpath(tempfile.mkdtemp(prefix="journal-entier-"))
        self.addCleanup(shutil.rmtree, bac, True)
        self.d = os.path.join(bac, "projet")
        shutil.copytree(self.modele, self.d)

    @staticmethod
    def git(d, *a):
        import subprocess
        # L'identité de l'environnement prime sur `-c` : une chaîne qui en pose une faussait l'essai.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_AUTHOR_", "GIT_COMMITTER_"))}
        subprocess.run(["git", "-c", "user.name=Alex Martin", "-c", "user.email=m@x"] + list(a),
                       cwd=d, check=True, capture_output=True, env=env)

    def joue(self, commande, agent=None):
        import json
        from unittest import mock
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        if agent:
            env["CLAUDE_PROJECT_DIR"] = os.path.join(self.d, agent)
            os.makedirs(env["CLAUDE_PROJECT_DIR"], exist_ok=True)
        ici = os.getcwd()
        os.chdir(self.d)
        try:
            with mock.patch.dict(os.environ, env, clear=True):
                journal.main(json.dumps({"tool_name": "Bash", "tool_input": {"command": commande}}))
        finally:
            os.chdir(ici)

    def lis(self):
        """`{nom: texte}`, l'heure, l'empreinte et le jour neutralisés."""
        import re
        rendu = {}
        for n in os.listdir(os.path.join(self.d, ".logs")):
            if n != "vieux.md":
                with open(os.path.join(self.d, ".logs", n), encoding="utf-8", newline="") as h:
                    t = re.sub(r"## \d\d:\d\d · `[0-9a-f]+`", "## HH:MM · `HASH`", h.read())
                rendu[re.sub(r"\d{4}-\d\d-\d\d", "JOUR", n)] = re.sub(r"\d{4}-\d\d-\d\d", "JOUR", t)
        return rendu

    def test_un_commit_ecrit_l_entete_du_jour_puis_l_entree(self):
        self.joue("git commit -m 'x'")
        self.assertEqual(self.lis(), {"JOUR.md": self.ENTETE + self.ENTREE % ""})

    def test_une_reecriture_se_dit(self):
        self.joue("git commit --amend -m 'x'")
        self.assertEqual(self.lis(), {"JOUR.md": self.ENTETE + self.ENTREE % " · réécriture (`--amend`)"})

    def test_hors_commit_rien_n_est_ecrit(self):
        self.joue("git status")
        self.assertEqual(self.lis(), {})

    def test_en_equipe_le_fichier_porte_le_nom_de_l_agent(self):
        self.joue("git commit -m 'x'", "agents/Alpha PO")
        self.assertEqual(self.lis(), {"JOUR-Alpha-PO.md": self.ENTETE + self.ENTREE % ""})

    def test_le_meme_commit_ne_s_ecrit_qu_une_fois_et_le_suivant_s_ajoute(self):
        self.joue("git commit -m x")
        self.joue("git commit -m x")
        self.assertEqual(self.lis(), {"JOUR.md": self.ENTETE + self.ENTREE % ""})
        self.git(self.d, "commit", "-q", "--allow-empty", "-m", "Un autre")
        self.joue("git commit -m x")
        t = self.lis()["JOUR.md"]
        self.assertTrue(t.startswith(self.ENTETE + self.ENTREE % ""), "l'entrée d'avant n'est pas réécrite")
        self.assertEqual(t.count("# Journal"), 1)
        self.assertIn("**Un autre**", t)


if __name__ == "__main__":
    unittest.main()
