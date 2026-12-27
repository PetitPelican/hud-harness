"""Les savoir-faire recopiés pour Antigravity : à jour, et rien d'autrui touché."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Copies(unittest.TestCase):
    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp())
        self.p = os.path.join(self.h, "depot", "agents", "DA")
        subprocess.run(["git", "init", "-q", os.path.join(self.h, "depot")], check=True)
        self.ecrit("banque/design/SKILL.md", "v1")
        self.ecrit("banque/design/scripts/a.py", "1")
        self.ecrit("banque/commun/SKILL.md", "commun")
        self.lie("banque/design", "depot/agents/DA/.claude/skills/design")
        self.lie("banque/commun", ".claude/skills/commun")
        self.inscrit(self.p)
        os.makedirs(self.chemin(".gemini/config"))

    def tearDown(self):
        shutil.rmtree(self.h)

    def chemin(self, rel):
        return os.path.join(self.h, *rel.split("/"))

    def ecrit(self, rel, t):
        os.makedirs(os.path.dirname(self.chemin(rel)), exist_ok=True)
        with open(self.chemin(rel), "w", encoding="utf-8") as f:
            f.write(t)

    def lit(self, rel):
        with open(self.chemin(rel), encoding="utf-8") as f:
            return f.read()

    def lie(self, vers, ou):
        os.makedirs(os.path.dirname(self.chemin(ou)), exist_ok=True)
        try:
            os.symlink(self.chemin(vers), self.chemin(ou))
        except OSError:
            if os.name != "nt":
                raise
            # Windows sans le droit de créer un lien : une jonction, la forme des
            # savoir-faire reliés sur un poste Windows.
            import _winapi
            _winapi.CreateJunction(self.chemin(vers), self.chemin(ou))

    def inscrit(self, *d):
        self.ecrit(".claude/plugins/installed_plugins.json",
                   json.dumps({"plugins": {"harnais@atelier": [{"projectPath": x} for x in d]}}))

    def lance(self, args, entree=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "HARNAIS_", "PLUGIN_"))}
        env.update(HOME=self.h, PLUGIN_DATA=os.path.join(self.h, "data"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run(["sh", os.path.join(RACINE, "bin", "harnais")] + args, env=env, cwd=self.p,
                           input=entree, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def debut(self):
        self.lance(["briefing"], json.dumps({"hookEventName": "SessionStart", "conversationId": "c",
                                             "cwd": self.p, "workspacePaths": [self.p]}))

    A = "depot/agents/DA/.agents/skills/"

    def test_le_debut_de_session_copie_et_suit_la_source(self):
        self.debut()
        self.assertFalse(os.path.islink(self.chemin(self.A + "design")))
        self.assertEqual(self.lit(self.A + "design/SKILL.md"), "v1")
        self.assertEqual(self.lit(self.A + "design/scripts/a.py"), "1")
        self.assertEqual(self.lit(".gemini/config/skills/commun/SKILL.md"), "commun")
        self.ecrit("banque/design/SKILL.md", "v2")
        os.remove(self.chemin("banque/design/scripts/a.py"))
        self.debut()
        self.assertEqual(self.lit(self.A + "design/SKILL.md"), "v2")
        self.assertFalse(os.path.exists(self.chemin(self.A + "design/scripts/a.py")))

    def test_claude_code_les_tient_aussi_et_pas_sans_antigravity(self):
        ouvre = lambda: self.lance(["briefing"], json.dumps({"hook_event_name": "SessionStart", "source": "startup"}))
        os.rmdir(self.chemin(".gemini/config"))
        ouvre()
        self.assertFalse(os.path.exists(self.chemin("depot/agents/DA/.agents")), "TÉMOIN : pas d'Antigravity")
        os.makedirs(self.chemin(".gemini/config"))
        ouvre()
        self.assertEqual(self.lit(self.A + "design/SKILL.md"), "v1")

    def test_retire_ce_qui_n_est_plus_branche_et_rien_d_autre(self):
        self.ecrit(self.A + "a-moi/SKILL.md", "à quelqu'un")
        self.debut()
        os.remove(self.chemin("depot/agents/DA/.claude/skills/design"))
        self.debut()
        self.assertFalse(os.path.exists(self.chemin(self.A + "design")))
        self.assertEqual(self.lit(self.A + "a-moi/SKILL.md"), "à quelqu'un")

    def test_un_homonyme_d_autrui_n_est_pas_ecrase(self):
        self.ecrit(self.A + "design/SKILL.md", "écrit à la main")
        self.assertIn("design", self.lance(["savoirs", self.p]))
        self.assertEqual(self.lit(self.A + "design/SKILL.md"), "écrit à la main")

    def test_une_copie_identique_faite_a_la_main_est_adoptee(self):
        shutil.copytree(self.chemin("banque/design"), self.chemin(self.A + "design"))
        self.debut()
        self.ecrit("banque/design/SKILL.md", "v2")
        self.debut()
        self.assertEqual(self.lit(self.A + "design/SKILL.md"), "v2")

    def test_les_copies_restent_hors_de_git(self):
        self.debut()
        self.debut()
        vu = subprocess.run(["git", "-C", self.chemin("depot"), "status", "--porcelain", "-uall"],
                            capture_output=True, text=True, check=True).stdout
        self.assertNotIn(".agents/", vu)
        x = self.lit("depot/.git/info/exclude")
        self.assertEqual(x.count("/agents/DA/.agents/skills/design/"), 1)

    def test_un_dossier_non_inscrit_ne_recoit_que_ceux_du_poste(self):
        self.inscrit()
        self.debut()
        self.assertFalse(os.path.exists(self.chemin("depot/agents/DA/.agents")))
        self.assertTrue(os.path.exists(self.chemin(".gemini/config/skills/commun/SKILL.md")))


if __name__ == "__main__":
    unittest.main()
