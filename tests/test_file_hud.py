# -*- coding: utf-8 -*-
"""La file d'attente de HUD dite à l'agent (25/12/2026), par les vrais hooks."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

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
        for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_ENTRYPOINT", "HARNAIS_JUGE"):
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

    def test_ce_qui_ouvre_un_tour(self):
        """Une relance de garde ou un résultat d'outil n'en ouvre pas ; un message arrivé pendant, si."""
        sys.path.insert(0, os.path.dirname(MAIN))
        import file_hud
        t = os.path.join(self.d, "tour.jsonl")
        texte = lambda c: {"type": "user", "message": {"content": c}}  # noqa: E731
        file = lambda m: {"type": "attachment", "attachment": {"type": "queued_command", "commandMode": m}}  # noqa: E731
        for e, attendu in ((texte("suite"), "2"), (file("prompt"), "2"), (file("task-notification"), "1"),
                           (texte("Stop hook feedback:\nx"), "1"),
                           (texte([{"type": "tool_result", "content": "ok"}]), "1"),
                           (dict(texte("résumé"), isCompactSummary=True), "1")):
            with open(t, "w", encoding="utf-8") as h:
                h.write("".join(json.dumps(x) + "\n" for x in (dict(texte("va"), uuid="1"), dict(e, uuid="2"))))
            self.assertEqual(file_hud.dernier_tour(t), attendu, e)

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
        self.assertIn("file HUD", self.fin("Une retouche faite.", tour="t2")[1],
                      "une demande jamais dite se dit, quelle que soit la fin")

    def test_ce_que_l_agent_sait_deja_ne_le_renvoie_que_s_il_conclut(self):
        """29/12 : la fin demandée par la garde (« fait, reste ») était renvoyée quand même."""
        self.file(["puis le logo"])
        self.message()
        self.assertNotIn("file HUD", self.fin("Une retouche faite, reste le logo.")[1])
        self.assertIn("file HUD", self.fin("Tout est fini.")[1], "TÉMOIN : le vrai crochet lit la fin")
        # Les autres tournures sans processus : le crochet vient d'être prouvé.
        sys.path.insert(0, os.path.dirname(MAIN))
        import file_hud
        etat = os.path.join(self.d, "etat")
        with mock.patch.dict(os.environ, HOME=self.d,
                             CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data")):
            dit = lambda t: file_hud.garde(SID, None, etat, t) is not None  # noqa: E731
            for t in ("Corrigé. Reste : publier la version.", "",
                      "La 1.3.2 est publiée ; le logo n'est pas terminé."):
                self.assertFalse(dit(t), t)
            for t in ("C'est terminé.", "Il ne reste plus rien à faire.", "Rien d'autre à faire.",
                      "Prêt à pousser.", "Je peux publier la version.",
                      "Tu veux que je pousse la branche ?", "Je publie la 1.4.0 ?"):
                self.assertTrue(dit(t), t)
                shutil.rmtree(etat)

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

    def outil(self, sous="journal", nom="Bash", **plus):
        return self.hook(sous, hook_event_name="PostToolUse", tool_name=nom,
                         tool_input={"command": "ls", "file_path": os.path.join(self.d, "x")}, **plus)

    def test_pendant_le_tour_une_demande_neuve_se_dit_une_seule_fois(self):
        """L'humain, 28/12 : un tour de 35 minutes, ses messages en attente depuis la cinquième."""
        self.assertEqual(self.outil(), (0, ""), "TÉMOIN : sans fichier, rien")
        self.file(["arrête la construction"])
        code, s = self.outil()
        self.assertEqual(code, 0, s)
        dit = json.loads(s)["hookSpecificOutput"]
        self.assertEqual(dit["hookEventName"], "PostToolUse")
        self.assertIn("arrête la construction", dit["additionalContext"])
        self.assertIn("rends la main", dit["additionalContext"])
        self.assertEqual(self.outil()[1], "", "pas à chaque outil")
        self.assertEqual(self.outil("usage", "Read")[1], "", "ni par l'autre crochet")
        self.file(["arrête la construction", "et le logo"])
        s = self.outil("usage", "Read")[1]
        self.assertIn("et le logo", s, "une lecture le dit aussi")
        self.assertIn("2 demande(s)", s)

    def test_pendant_le_tour_ce_que_le_debut_a_dit_ne_se_redit_pas(self):
        self.file(["puis le logo"])
        self.assertIn("puis le logo", self.message())
        self.assertEqual(self.outil()[1], "")

    def test_les_temoins_de_plus_de_sept_jours_s_effacent(self):
        d = os.path.join(self.d, "data", "file-hud")
        os.makedirs(d)
        for nom, jours in (("vieux.a", 8), ("jeune.b", 6)):
            p = os.path.join(d, nom)
            open(p, "w").close()
            os.utime(p, (time.time() - jours * 86400,) * 2)
        self.file(["puis le logo"])
        self.message()
        self.assertEqual(sorted(n for n in os.listdir(d) if not n.startswith(SID)), ["jeune.b"])

    def test_pendant_le_tour_silence_en_pause_et_chez_un_sous_agent(self):
        self.file(["puis le logo"], paused=True)
        self.assertEqual(self.outil()[1], "", "file en pause : rendre la main ne ferait rien partir")
        self.file(["puis le logo"])
        self.assertEqual(self.outil(agent_id="a1")[1], "", "un sous-agent ne rend pas la main")
        self.assertIn("puis le logo", self.outil()[1], "et il ne consomme pas l'avis de l'agent")

    def test_bash_ne_le_dit_pas_deux_fois(self):
        """Bash passe par les deux crochets ; un seul parle."""
        self.file(["puis le logo"])
        self.assertEqual(self.outil("usage", "Bash")[1], "")
        self.assertIn("puis le logo", self.outil("journal", "Bash")[1])

    def courrier(self):
        """Un message de coéquipier en attente : un renvoi qui peut attendre."""
        sys.path.insert(0, os.path.dirname(MAIN))
        import boite
        with mock.patch.dict(os.environ, HOME=self.d):
            racine, moi, _ = boite.equipe(self.po)
            d = boite._case(racine, moi)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "1.json"), "w", encoding="utf-8") as h:
            json.dump({"de": "OPS", "texte": "relis le lot"}, h)

    def test_en_fin_de_tour_la_demande_de_l_humain_passe_avant_les_renvois_qui_peuvent_attendre(self):
        self.courrier()
        self.file(["puis le logo"])
        self.assertIn("file HUD", self.fin("Fait.")[1])
        code, s = self.fin("Fait, reste le logo.")
        self.assertEqual(code, 0, s)
        self.assertNotIn("relis le lot", s)
        os.remove(os.path.join(self.d, ".agent-cockpit", "files", SID + ".json"))
        code, s = self.fin("Le logo est fait.", tour="t2")
        self.assertEqual(code, 2, "TÉMOIN : le renvoi n'est que reporté, jamais perdu")
        self.assertIn("relis le lot", s)

    def test_en_fin_de_tour_la_file_en_pause_ne_reporte_rien(self):
        self.courrier()
        self.file(["puis le logo"], paused=True)
        self.fin("Fait.")
        self.assertIn("relis le lot", self.fin("Fait.")[1])


if __name__ == "__main__":
    unittest.main()
