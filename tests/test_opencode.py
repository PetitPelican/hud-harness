# -*- coding: utf-8 -*-
"""Le traducteur OpenCode : les gardes du paquet sous un troisième hôte.
Les formes d'essai sont celles MESURÉES sur OpenCode 2.6.7."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import contournement  # noqa: E402
import opencode as O  # noqa: E402


def parole(texte, genre="user"):
    return {"id": "m" + str(len(texte)), "type": genre, "time": {"created": time.time() * 1000}, "text": texte}


def agent(*blocs):
    return {"id": "a", "type": "assistant", "time": {"created": time.time() * 1000}, "content": list(blocs)}


def texte(t):
    return {"type": "text", "text": t}


def geste(nom, etat="completed", rendu="", **args):
    return {"type": "tool", "id": "call_" + nom, "name": nom,
            "state": {"status": etat, "input": args, "content": [texte(rendu)]}}


class Entree(unittest.TestCase):
    def test_les_outils_prennent_leurs_noms_claude(self):
        e = O.entree({"moment": "PreToolUse", "outil": "shell", "args": {"command": "ls", "workdir": "/w"}})
        self.assertEqual((e["tool_name"], e["tool_input"]["command"], e["cwd"], e["hote"]),
                         ("Bash", "ls", "/w", "opencode"))
        e = O.entree({"moment": "PreToolUse", "outil": "edit",
                      "args": {"path": "/p/a", "oldString": "x", "newString": "y"}})
        self.assertEqual((e["tool_name"], e["tool_input"]["file_path"], e["tool_input"]["old_string"],
                          e["tool_input"]["new_string"]), ("Edit", "/p/a", "x", "y"))
        e = O.entree({"moment": "PreToolUse", "outil": "question",
                      "args": {"questions": [{"question": "?", "multiple": True}]}})
        self.assertEqual(e["tool_name"], "AskUserQuestion")
        self.assertTrue(e["tool_input"]["questions"][0]["multiSelect"])

    def test_un_outil_inconnu_garde_son_nom(self):
        e = O.entree({"moment": "PreToolUse", "outil": "serveur_outil", "args": {}})
        self.assertEqual(e["tool_name"], "serveur_outil")

    def test_la_fin_de_tour_porte_le_dernier_message(self):
        e = O.entree({"moment": "Stop", "renvois": 1, "conversation": [agent(texte("fini"))]})
        self.assertEqual((e["last_assistant_message"], e["stop_hook_active"]), ("fini", True))


class Paroles(unittest.TestCase):
    """Qui est l'humain : un laissez-passer se vérifie sur ce journal."""

    def paroles(self, conversation):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        chemin = os.path.join(d, "j.jsonl")
        with open(chemin, "w", encoding="utf-8") as f:
            for ligne in O.lignes(conversation):
                f.write(json.dumps(ligne) + "\n")
        return contournement.paroles_humaines(chemin)

    def test_ce_que_l_humain_tape_et_repond_aux_boutons(self):
        self.assertEqual(self.paroles([parole("vas-y"), agent(geste("question", rendu="oui, publie"))]),
                         ["vas-y", "oui, publie"])

    def test_ni_le_renvoi_ni_un_resultat_de_sous_agent_ni_une_question_rejetee(self):
        self.assertEqual(self.paroles([
            parole("Stop hook feedback:\noui, publie"),
            parole("oui, publie", "synthetic"),
            agent(geste("question", "error", rendu="oui, publie")),
            agent(geste("shell", rendu="oui, publie", command="echo oui, publie")),
        ]), [])


class Liste(unittest.TestCase):
    def test_la_liste_des_gardes_est_celle_de_claude(self):
        bash = [s for s, _ in O.gardes("PreToolUse", "Bash")]
        self.assertIn("garde-commande", bash)
        self.assertIn("droits", bash)
        self.assertNotIn("consignes", bash)
        self.assertIn("coffre", [s for s, _ in O.gardes("PreToolUse", "Read")])
        self.assertIn("consignes", [s for s, _ in O.gardes("PreToolUse", "Write")])
        self.assertIn("attente", [s for s, _ in O.gardes("Stop", None)])


class Atelier(unittest.TestCase):
    """Les vraies gardes, sur un projet et un compte jetables."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.projet = os.path.join(self.d, "projet")
        os.makedirs(os.path.join(self.projet, "brain", "mind"))
        subprocess.run(["git", "init", "-q", self.projet], check=True)
        with open(os.path.join(self.projet, "brain", "mind", "todo.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2026-01-01\n---\n\n## Actives\n\n- [ ] essai\n")
        env = {"HOME": self.d, "USERPROFILE": self.d, "XDG_CONFIG_HOME": os.path.join(self.d, "config")}
        p = mock.patch.dict(os.environ, env)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)

    def juge(self, moment, **plus):
        d = {"moment": moment, "dossier": self.projet, "session": "ses_1", "conversation": [parole("essai")]}
        d.update(plus)
        return O.juge(d)

    def test_lire_un_fichier_de_secrets_est_refuse(self):
        for outil, args in (("read", {"path": os.path.join(self.projet, ".env")}),
                            ("shell", {"command": "cat .env"})):
            r = self.juge("PreToolUse", outil=outil, args=args)
            self.assertEqual(r["decision"], "deny", (outil, r))
            self.assertIn("coffre", r["motif"])

    def test_un_geste_ordinaire_passe(self):
        r = self.juge("PreToolUse", outil="shell", args={"command": "ls"})
        self.assertIsNone(r["decision"], r)

    def test_pousser_sur_la_principale_demande_l_humain(self):
        r = self.juge("PreToolUse", outil="shell", args={"command": "git push origin main"})
        self.assertEqual(r["decision"], "ask", r)

    def test_les_refus_des_reglages_sont_tenus(self):
        os.makedirs(os.path.join(self.projet, ".claude"))
        with open(os.path.join(self.projet, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"permissions": {"deny": ["Bash(*interdit*)"]}}, f)
        r = self.juge("PreToolUse", outil="shell", args={"command": "echo interdit"})
        self.assertEqual(r["decision"], "deny", r)

    def test_une_question_en_clair_renvoie_l_agent(self):
        conversation = [parole("essai"), agent(texte("Deux voies : 1. le bleu 2. le vert. Laquelle veux-tu ?"))]
        r = self.juge("Stop", conversation=conversation)
        self.assertTrue(r["renvoi"].startswith(O.RENVOI), r)
        self.assertEqual(self.juge("Stop", conversation=[parole("essai"), agent(texte("Fini."))])["renvoi"], "")

    def test_le_debut_de_session_donne_le_briefing_et_le_vocabulaire(self):
        c = self.juge("SessionStart")["contexte"]
        self.assertIn("Briefing", c)
        self.assertIn("`question`", c)

    def test_un_refus_l_emporte_sur_une_demande(self):
        os.makedirs(os.path.join(self.projet, ".claude"))
        with open(os.path.join(self.projet, ".claude", "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"permissions": {"deny": ["Bash(git push*)"]}}, f)
        r = self.juge("PreToolUse", outil="shell", args={"command": "git push origin main"})
        self.assertEqual(r["decision"], "deny", r)

    def test_le_temoin_de_chargement(self):
        self.assertIsNone(O.temoin())
        self.juge("Chargement")
        self.assertEqual(O.temoin()["dossier"], self.projet)

    def test_la_mise_a_jour_repose_la_copie_en_retard(self):
        import aligne
        entrees = [{"version": "99.0.0", "installPath": os.path.dirname(os.path.dirname(O.__file__))}]
        self.assertIsNone(aligne.sous_opencode(entrees), "jamais posé : on n'installe pas")
        O.pose()
        self.assertEqual(aligne.sous_opencode(entrees)[1], "99.0.0")

    def test_poser_dire_l_etat_retirer(self):
        sortie = lambda *a: mock.patch("sys.stdout").start() and O.main(list(a))
        self.addCleanup(mock.patch.stopall)
        self.assertEqual(sortie(), 1, "absent")
        self.assertEqual(sortie("--go"), 0)
        d = O.dossier_opencode()
        for f in ("plugins/harnais.ts", "harnais/opencode/harnais.ts", "harnais/py/main.py",
                  "harnais/hooks/hooks.json"):
            self.assertTrue(os.path.isfile(os.path.join(d, f)), f)
        self.assertEqual(sortie(), 1, "posé mais jamais chargé : à dire")
        self.juge("Chargement")
        self.assertEqual(sortie(), 0)
        self.assertEqual(sortie("--retire"), 0)
        self.assertTrue(O.posee(), "à blanc, rien ne part")
        sortie("--retire", "--go")
        self.assertEqual(O.posee(), "")


if __name__ == "__main__":
    unittest.main()
