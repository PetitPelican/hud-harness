# -*- coding: utf-8 -*-
"""Le filet : les refus écrits dans les réglages de l'hôte, sans toucher ceux de l'humain."""
import contextlib
import fnmatch
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import coffre  # noqa: E402
import filet  # noqa: E402


def verdict(cible):
    """Ce qu'OpenCode déciderait : la dernière règle qui parle gagne (mesuré)."""
    effet = "allow"
    for r in filet.regles("opencode"):
        if fnmatch.fnmatchcase(cible, r["resource"]):
            effet = r["effect"]
    return effet


class Filet(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="filet-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        p = mock.patch.dict(os.environ, {"HOME": self.d, "USERPROFILE": self.d,
                                         "XDG_CONFIG_HOME": os.path.join(self.d, "config")})
        p.start()
        self.addCleanup(p.stop)
        for h in filet.HOTES:
            os.makedirs(os.path.dirname(filet.fichier(h)))

    def dit(self, *args):
        s = io.StringIO()
        with contextlib.redirect_stdout(s), contextlib.redirect_stderr(s):
            return filet.main(list(args)), s.getvalue()

    def lit(self, h):
        with open(filet.fichier(h), encoding="utf-8") as f:
            return json.load(f)

    def ecrit(self, h, texte):
        with open(filet.fichier(h), "w", encoding="utf-8") as f:
            f.write(texte)

    def test_a_blanc_rien_ne_s_ecrit(self):
        self.assertEqual(self.dit()[0], 1)
        for h in filet.HOTES:
            self.assertFalse(os.path.exists(filet.fichier(h)))

    def test_poser_deux_fois_puis_retirer_ne_laisse_rien(self):
        for _ in range(2):
            self.assertEqual(self.dit("--go")[0], 0)
        self.assertEqual(self.lit("opencode")["policies"], filet.regles("opencode"))
        self.assertEqual(self.lit("antigravity")["permissions"]["deny"], filet.regles("antigravity"))
        self.assertEqual(self.dit("--retire", "--go")[0], 0)
        for h in filet.HOTES:
            self.assertFalse(os.path.exists(filet.fichier(h)), h)

    def test_les_reglages_de_l_humain_reviennent_a_l_identique(self):
        a_lui = {"opencode": {"model": "x", "policies": [filet.regles("opencode")[0],
                                                         {"action": "tool.use", "resource": "shell:rm *",
                                                          "effect": "deny"}]},
                 "antigravity": {"theme": "x", "permissions": {"allow": ["command(ls)"], "deny": [
                     filet.regles("antigravity")[0], "command(rm)"]}}}
        for h, j in a_lui.items():
            self.ecrit(h, json.dumps(j))
        self.assertEqual(self.dit("--go")[0], 0)
        self.assertNotEqual(self.lit("opencode"), a_lui["opencode"])
        self.assertEqual(self.dit("--retire", "--go")[0], 0)
        for h, j in a_lui.items():
            self.assertEqual(self.lit(h), j, "sa règle, identique à une des nôtres, reste")

    def test_une_ancienne_regle_a_nous_part_a_la_pose_suivante(self):
        vieille = {"action": "tool.use", "resource": "read:vieux", "effect": "deny"}
        with mock.patch.object(filet, "regles", return_value=[vieille]):
            filet.change("opencode")
        filet.change("opencode")
        self.assertNotIn(vieille, self.lit("opencode")["policies"])

    def test_un_fichier_illisible_n_est_jamais_recrit(self):
        for texte in ('{ // note\n "model": "x" }', "[]", '{"policies": {}}'):
            self.ecrit("opencode", texte)
            code, dit = self.dit("opencode", "--go")
            self.assertEqual(code, 1)
            self.assertIn("rien n'est écrit", dit)
            with open(filet.fichier("opencode"), encoding="utf-8") as f:
                self.assertEqual(f.read(), texte)

    def test_hote_absent_ou_inconnu(self):
        shutil.rmtree(os.path.join(self.d, ".gemini"))
        self.assertIn("pas installé", self.dit("antigravity", "--go")[1])
        self.assertFalse(os.path.exists(os.path.join(self.d, ".gemini")))
        self.assertEqual(self.dit("autre")[0], 2)

    def test_opencode_refuse_ce_que_le_coffre_refuse_et_rien_d_autre(self):
        for n in (".env", ".env.local", ".npmrc", ".mcp.json", "cle.pem", "id_ed25519",
                  "client_secret_1.json", ".aws/credentials", ".secrets/x"):
            for f in ([n] if "/" not in n else []) + ["/p/" + n]:
                self.assertTrue(coffre.fichier_secret(f), f)
                self.assertEqual(verdict("read:" + f), "deny", f)
        for f in (".env.example", "/p/.env.sample", "/p/environnement.ts", "/p/package.json",
                  "/p/id_rsa.pub", "/p/token.ts"):
            self.assertFalse(coffre.fichier_secret(f), f)
            self.assertEqual(verdict("read:" + f), "allow", f)
        self.assertEqual(verdict("shell:cat app/.env"), "deny")
        for c in ("cat .env.example", "grep -oE '^[A-Z_][A-Z0-9_]*=' .env", "cp .env.example .env"):
            self.assertEqual(verdict("shell:" + c), "allow", c)


class Base(unittest.TestCase):
    def test_un_traducteur_n_importe_jamais_l_autre(self):
        py = os.path.join(os.path.dirname(__file__), "..", "py")
        for f, autre in (("opencode.py", "antigravity"), ("antigravity.py", "opencode"),
                         ("hote.py", "opencode"), ("hote.py", "antigravity")):
            with open(os.path.join(py, f), encoding="utf-8") as h:
                t = h.read()
            self.assertNotRegex(t, r"(?m)^\s*(import|from) %s\b" % autre, f)


if __name__ == "__main__":
    unittest.main()
