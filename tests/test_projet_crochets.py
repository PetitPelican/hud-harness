"""Les gardes d'un projet, jouées sous Antigravity — et seulement là."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "py"))
import antigravity as A     # noqa: E402

GARDE = """import json, sys
c = json.load(sys.stdin)
cmd = json.dumps(c.get("tool_input"))
for mot, v in (("PROD", "deny"), ("FUSION", "ask")):
    if mot in cmd:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
              "permissionDecision": v, "permissionDecisionReason": "motif-" + mot}}))
if "PANNE" in cmd:
    sys.exit(1)
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.h = os.path.realpath(tempfile.mkdtemp())
        self.p = os.path.join(self.h, "projet")
        self.ecrit(os.path.join(self.p, "garde.py"), GARDE)
        self.ecrit(os.path.join(self.p, "fin.py"), "import sys\nsys.stderr.write('charte-rouge')\nsys.exit(2)\n")
        cmd = lambda f: {"type": "command", "command": 'python3 "${CLAUDE_PROJECT_DIR}/%s"' % f, "timeout": 20}
        self.ecrit(os.path.join(self.p, ".claude", "settings.json"), json.dumps({"hooks": {
            "PreToolUse": [{"matcher": "Bash|mcp__.*", "hooks": [cmd("garde.py")]}],
            "Stop": [{"hooks": [cmd("fin.py")]}]}}))
        self.inscrit(self.p)

    def tearDown(self):
        shutil.rmtree(self.h)

    def ecrit(self, f, t):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            h.write(t)

    def inscrit(self, *dossiers):
        self.ecrit(os.path.join(self.h, ".claude", "plugins", "installed_plugins.json"),
                   json.dumps({"plugins": {"harnais@atelier": [{"projectPath": d} for d in dossiers]}}))

    def joue(self, moment, commande=None, outil="run_command"):
        d = {"hookEventName": moment, "conversationId": "c", "workspacePaths": [self.p], "cwd": self.p}
        if commande is not None:
            d["toolCall"] = {"id": "1", "name": outil, "args": {"CommandLine": commande, "Path": commande}}
        # Par le VRAI lanceur et avec la charge brute d'Antigravity : traduire ici à
        # sa place avait caché un relais jamais branché (25/12).
        env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE_", "HARNAIS_", "PLUGIN_"))}
        env.update(HOME=self.h, PLUGIN_DATA=os.path.join(self.h, "data"), PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run(["sh", os.path.join(RACINE, "bin", "harnais"), "crochets-projet"],
                           input=json.dumps(d), capture_output=True, text=True, env=env, cwd=self.p)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None


class Gardes(Base):
    def verdict(self, commande, **k):
        r = self.joue("PreToolUse", commande, **k)
        return r and r["decision"]

    def test_refus_demande_et_temoin(self):
        self.assertEqual(self.verdict("toucher PROD"), "deny")
        self.assertEqual(self.verdict("FUSION"), "force_ask")
        self.assertIsNone(self.verdict("ls"), "TÉMOIN : un geste anodin passe")

    def test_une_garde_en_panne_refuse(self):
        self.assertEqual(self.verdict("PANNE"), "deny")

    def test_le_motif_d_outil_filtre(self):
        self.assertIsNone(self.verdict("PROD", outil="view_file"))

    def test_la_fin_de_tour_est_retenue(self):
        r = self.joue("Stop")
        self.assertEqual((r["decision"], r["reason"]), ("continue", "charte-rouge"))

    def test_un_dossier_non_inscrit_n_execute_rien(self):
        self.inscrit(os.path.join(self.h, "ailleurs"))
        self.assertIsNone(self.verdict("PROD"))

    def test_sous_claude_code_rien_n_est_rejoue(self):
        r = subprocess.run([sys.executable, os.path.join(RACINE, "py", "main.py"), "crochets-projet"],
                           input=json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                             "tool_input": {"command": "PROD"}}),
                           capture_output=True, text=True,
                           env=dict(os.environ, HOME=self.h, CLAUDE_PROJECT_DIR=self.p))
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_le_manifeste_la_declare_avant_l_outil_et_en_fin_de_tour(self):
        h = json.loads(A.manifeste()[1])["harnais"]
        dit = lambda x: json.dumps(x).count("bin/harnais crochets-projet")
        self.assertEqual((dit(h["PreToolUse"]), dit(h["Stop"])), (1, 1))
        with open(os.path.join(RACINE, "hooks", "hooks.json"), encoding="utf-8") as f:
            self.assertNotIn("crochets-projet", f.read())


if __name__ == "__main__":
    unittest.main()
