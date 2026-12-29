# -*- coding: utf-8 -*-
"""`harnais mise-a-niveau` (0.17.0) — sur des projets FABRIQUÉS, jamais sur un vrai.

Elle COMPLÈTE un projet à `brain/` ou une équipe, sans rien déplacer ni écraser ;
l'ancienne organisation est reconnue, nommée, refusée."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import memoire  # noqa: E402
import niveau  # noqa: E402
from memoire import Forme  # noqa: E402


def git(d, *a):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + list(a), cwd=d,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return r.returncode, r.stdout.decode("utf-8", "replace").strip()


def ecris(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as h:
        h.write(t)


def lis(p):
    with open(p, encoding="utf-8") as h:
        return h.read()


def sep(x):
    """Un chemin lu sans égard au séparateur : sous Windows `C:\\a\\b/c` (et `\\\\` dans
    un JSON brut) vaut `C:/a/b/c`. Sur Mac, l'identité — l'essai n'y perd rien."""
    return x.replace("\\\\", "/").replace("\\", "/")


def lance(args):
    s = io.StringIO()
    with contextlib.redirect_stdout(s):
        rc = niveau.main(args)
    return rc, s.getvalue()


def inventaire(r):
    d = {}
    for b, ds, fs in os.walk(r):
        ds[:] = [x for x in ds if x != ".git"]
        for f in fs:
            p = os.path.join(b, f)
            with open(p, "rb") as h:
                d[os.path.relpath(p, r).replace(os.sep, "/")] = hashlib.sha256(h.read()).hexdigest()
    return d


class Base(unittest.TestCase):
    def setUp(self):
        self.maison = os.path.realpath(tempfile.mkdtemp(prefix="niveau-"))
        self.addCleanup(shutil.rmtree, self.maison, True)
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = self.maison
        self.addCleanup(self._remet)
        # UNE MAISON NEUVE N'A PAS D'IDENTITÉ GIT, et la mise à niveau enregistre.
        # Sous Windows git ne la devine pas : « Author identity unknown »
        # (mesuré sur un poste Windows le 28/10/2026). Un poste réel en a une.
        identite = mock.patch.dict(os.environ, {
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        identite.start()
        self.addCleanup(identite.stop)

    def _remet(self):
        if self._home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._home


class DejaBrain(Base):
    def test_un_projet_brain_ne_recoit_que_ce_qui_manque(self):
        p = os.path.join(self.maison, "Neuf")
        os.makedirs(p)
        git(p, "init", "-q", "-b", "main")
        ecris(os.path.join(p, "brain/fact/base.md"), "---\ncap: x\n---\n")
        ecris(os.path.join(p, "brain/mind/state.md"), "s\n")
        rc, out = lance([p, "--apply"])          # rien ne bouge : pas besoin d'arrêter
        self.assertEqual(rc, 0, out)
        self.assertEqual(lis(os.path.join(p, "brain/mind/state.md")), "s\n", "écrasé")
        self.assertFalse(os.path.exists(os.path.join(p, "brain/fact/rules.md")),
                         "lot 3.1 : une fiche naît avec son premier fait, jamais en gabarit")
        rc, out = lance([p])
        self.assertIn("Déjà à niveau", out)

    def refuse(self, nom, *fichiers):
        """Le projet porte ces fichiers : la commande refuse, et rien n'est écrit."""
        p = os.path.join(self.maison, nom)
        os.makedirs(p)
        git(p, "init", "-q", "-b", "main")
        for f in fichiers:
            ecris(os.path.join(p, f), "x\n")
        avant = inventaire(p)
        rc, out = lance([p, "--apply", "--agents-arretes"])
        self.assertEqual(rc, 2, out)
        self.assertEqual(inventaire(p), avant, "un projet refusé a été touché")
        return out

    def test_a_cheval_bloque(self):
        out = self.refuse("Cheval", "brain/fact/base.md", ".fact/base.md")
        self.assertIn("`brain/` ET `.fact/`", out)

    def test_l_ancienne_organisation_est_nommee_avec_la_version_qui_la_convertit(self):
        for nom, f in (("EnPlace", ".fact/base.md"), ("Deportee", "memoire/.fact/base.md")):
            out = self.refuse(nom, f)
            self.assertIn("l'ancienne organisation", out)
            self.assertIn("-b v%s " % memoire.VERSION_QUI_CONVERTIT, out)

    def test_le_diagnostic_de_l_atelier_compte_les_projets_a_reprendre(self):
        self.refuse("Vieux", ".fact/base.md")
        rc, out = lance(["--atelier", self.maison])
        self.assertEqual(rc, 0)
        self.assertIn("Ce projet garde sa mémoire dans `.fact/`", out)
        self.assertIn("1 projet(s) à reprendre", out)


class UnDossierParAgent(unittest.TestCase):
    """0.18.0 — sur une équipe déjà déménagée, la mise à niveau COMPLÈTE au bon
    endroit et ne recrée jamais `brain/` (défaut trouvé le 14/10/2026 par le
    contrôle de bout en bout : elle y posait onze fichiers)."""

    def test_completer_sans_recreer_brain(self):
        import contextlib
        import io
        import shutil
        import tempfile
        sys.path.insert(0, os.path.dirname(__file__))
        import banc_equipe
        d = os.path.realpath(tempfile.mkdtemp(prefix="niveau-v3-"))
        self.addCleanup(shutil.rmtree, d, True)
        x = banc_equipe.construis(d)
        os.remove(os.path.join(x, "agents", "PO", "todo.md"))
        with contextlib.redirect_stdout(io.StringIO()):
            code = niveau.main([x, "--apply"])
        self.assertEqual(code, 0)
        self.assertFalse(os.path.exists(os.path.join(x, "brain")))
        self.assertFalse(os.path.exists(os.path.join(x, "fact", "rules.md")),
                         "lot 3.1 : une fiche naît avec son premier fait, jamais en gabarit")
        self.assertTrue(os.path.isfile(os.path.join(x, "agents", "PO", "todo.md")))
        with open(os.path.join(x, "fact", "base.md"), encoding="utf-8") as h:
            self.assertIn("cap: un banc", h.read(), "TÉMOIN : un fait existant n'est jamais écrasé")

if __name__ == "__main__":
    unittest.main()
