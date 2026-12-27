# -*- coding: utf-8 -*-
"""La file d'attente de HUD dite à l'agent (25/12/2026), par les vrais hooks."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(__file__)
sys.path.insert(0, ICI)
import banc_equipe  # noqa: E402

MAIN = os.path.abspath(os.path.join(ICI, "..", "py", "main.py"))
SID = "11111111-2222-3333-4444-555555555555"


class FileHud(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="file-hud-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        x = os.path.join(self.d, "alpha")
        os.makedirs(x)
        banc_equipe.construis(x)
        self.po = os.path.join(x, "agents", "PO")

    def file(self, messages, paused=False, sid=SID):
        d = os.path.join(self.d, ".agent-cockpit", "files")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, sid + ".json"), "w", encoding="utf-8") as h:
            json.dump({"paused": paused, "messages": messages}, h)

    def hook(self, sous, **entree):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.po, HOME=self.d,
                   CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data"),
                   HARNAIS_RELECTURE_SIMULEE="1", PYTHONUTF8="1")
        for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_ENTRYPOINT", "HARNAIS_JUGE", "HARNAIS_GUICHET"):
            env.pop(k, None)
        r = subprocess.run([sys.executable, MAIN, sous], cwd=self.po, env=env, capture_output=True,
                           input=json.dumps(dict({"session_id": SID}, **entree)).encode())
        return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

    def message(self):
        return self.hook("briefing", hook_event_name="UserPromptSubmit", prompt="continue")[1]

    def fin(self, dit, tour="t1"):
        t = os.path.join(self.d, "conv.jsonl")
        with open(t, "w", encoding="utf-8") as h:
            h.write(json.dumps({"type": "user", "uuid": tour, "message": {"content": "continue"}}) + "\n")
        return self.hook("attente", last_assistant_message=dit, transcript_path=t)

    def test_au_message_la_file_se_dit(self):
        self.assertNotIn("file HUD", self.message(), "TÉMOIN : sans fichier, rien")
        self.file(["ne pousse pas\nencore", "puis le logo"])
        s = self.message()
        self.assertIn("file HUD : 2 message(s)", s)
        self.assertIn("ne pousse pas encore", s)

    def test_toute_fin_de_tour_dit_ce_qui_reste_une_fois_par_tour(self):
        """L'humain, 25/12 : « qu'en fin de tour il sache si il lui reste de choses à faire »."""
        self.file(["encore une retouche"])
        code, s = self.fin("La retouche est faite, tout est fini.")
        self.assertEqual(code, 2, s)
        self.assertIn("file HUD", s)
        self.file(["encore une retouche", "et le logo"])
        self.assertNotIn("file HUD", self.fin("Une retouche faite.")[1], "une relance par tour")
        self.assertIn("file HUD", self.fin("Une retouche faite.", tour="t2")[1], "le tour suivant le redit")

    def test_file_en_pause_dite_aussi(self):
        self.file(["x"], paused=True)
        self.assertIn("en pause", self.fin("Fait.")[1])

    def test_temoins_pas_de_renvoi(self):
        self.assertNotIn("file HUD", self.fin("Je pousse ?")[1])
        self.file([], sid=SID)
        self.assertNotIn("file HUD", self.fin("Fait.")[1])
        os.remove(os.path.join(self.d, ".agent-cockpit", "files", SID + ".json"))
        self.file(["x"], sid="99999999-autre")
        self.assertNotIn("file HUD", self.fin("Fait.")[1])

if __name__ == "__main__":
    unittest.main()
