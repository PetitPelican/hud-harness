# -*- coding: utf-8 -*-
"""UN PROJET RESTÉ SUR L'ANCIENNE ORGANISATION (1.4.0) : chaque commande le reconnaît,
le nomme avec la marche à suivre, et n'y touche pas. Lancé comme Claude Code le lance."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import env_windows  # noqa: E402

RACINE = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENTREE = b'{"session_id":"s","hook_event_name":"%s","prompt":"bonjour"}'
COMMANDES = {
    "briefing": (["briefing"], ENTREE % b"SessionStart", 0),
    "diagnostic": (["diagnostic"], b"", 0),
    "adopte": (["adopte", "--go"], b"", 2),
    "mise-a-niveau": (["mise-a-niveau", "--apply"], b"", 2),
    "equipe": (["equipe", "--project-root", ".", "--agents", "A,B", "--apply"], b"", None),
}
FORMES = {".fact": (".fact/base.md", ".mind/state.md"),
          "memoire": ("memoire/.fact/base.md", "memoire/.mind/state.md"),
          ".mind": (".mind/state.md", ".mind/todo.md")}


class AncienProjet(unittest.TestCase):

    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp(prefix="ancienne-"))
        self.addCleanup(shutil.rmtree, self.h, True)
        self.env = dict(env_windows.essentiel(), PATH=os.environ.get("PATH", "/usr/bin:/bin"),
                        HOME=self.h, USERPROFILE=self.h, LANG="C.UTF-8", PYTHONUTF8="1",
                        CLAUDE_PLUGIN_DATA=os.path.join(self.h, "donnees"))

    def projet(self, nom, fichiers):
        p = os.path.join(self.h, nom)
        os.makedirs(p)
        for f in fichiers:
            os.makedirs(os.path.dirname(os.path.join(p, f)), exist_ok=True)
            with open(os.path.join(p, f), "w", encoding="utf-8") as h:
                h.write("---\ncap: le vieux cap\nmaj: 2026-01-01\n---\n")
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=p, check=True)
        return p

    def lance(self, p, args, entree):
        r = subprocess.run([sys.executable, os.path.join(RACINE, "py", "main.py")] + args, cwd=p,
                           env=dict(self.env, CLAUDE_PROJECT_DIR=p), input=entree,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return r.returncode, (r.stdout + r.stderr).decode("utf-8", "replace")

    @staticmethod
    def fichiers(p):
        return sorted(os.path.relpath(os.path.join(b, f), p).replace(os.sep, "/")
                      for b, ds, fs in os.walk(p) for f in fs
                      if ".git" not in b.split(os.sep) and f != ".briefing.json")

    def joue(self, nom, vieux, commande):
        args, entree, attendu = COMMANDES[commande]
        p = self.projet("%s-%s" % (nom.strip("."), commande), vieux)
        rc, out = self.lance(p, args, entree)
        return nom, commande, attendu, rc, out, self.fichiers(p)

    def test_chaque_commande_le_nomme_et_n_y_touche_pas(self):
        with ThreadPoolExecutor(6) as ex:
            jeux = [ex.submit(self.joue, n, v, c) for n, v in FORMES.items() for c in COMMANDES]
            for nom, commande, attendu, rc, out, apres in (j.result() for j in jeux):
                with self.subTest(forme=nom, commande=commande):
                    self.assertIn("`%s/`, l'ancienne organisation" % nom, out)
                    self.assertNotIn("le vieux cap", out, "une mémoire qui n'est plus servie a été lue")
                    self.assertEqual(apres, sorted(FORMES[nom]), "le projet a été touché")
                    if attendu is not None:
                        self.assertEqual(rc, attendu, out)

    def test_temoin_un_projet_neuf_n_est_pas_dit_ancien(self):
        rc, out = self.lance(self.projet("neuf", ("memoire/notes.md",)), *COMMANDES["briefing"][:2])
        self.assertEqual(rc, 0, out)
        self.assertNotIn("ancienne organisation", out)


if __name__ == "__main__":
    unittest.main()
