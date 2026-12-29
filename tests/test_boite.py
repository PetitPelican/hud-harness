# -*- coding: utf-8 -*-
"""La boîte aux lettres d'équipe (25/12/2026), par les vrais hooks."""
import json
import os
import shutil
import socket
import threading
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(__file__)
sys.path.insert(0, ICI)
import banc_equipe  # noqa: E402

MAIN = os.path.abspath(os.path.join(ICI, "..", "py", "main.py"))


class _Bac(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="boite-"))
        self.addCleanup(shutil.rmtree, self.d, True)
        x = os.path.join(self.d, "alpha")
        os.makedirs(x)
        banc_equipe.construis(x)
        agents = os.path.join(x, "agents")
        self.po = os.path.join(agents, "PO")
        self.da = os.path.join(agents, "DA")
        if not os.path.isdir(self.da):
            shutil.copytree(self.po, self.da)

    def lance(self, ou, sous, *args, entree=None):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=ou, HOME=self.d, USERPROFILE=self.d,
                   CLAUDE_PLUGIN_DATA=os.path.join(self.d, "data"),
                   HARNAIS_RELECTURE_SIMULEE="1", PYTHONUTF8="1")
        for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_CODE_ENTRYPOINT", "HARNAIS_JUGE",
                  "CLAUDE_CONFIG_DIR"):
            env.pop(k, None)
        r = subprocess.run([sys.executable, MAIN, sous] + list(args), cwd=ou, env=env, capture_output=True,
                           input=json.dumps(dict({"session_id": "s-%s" % os.path.basename(ou)}, **entree)).encode()
                           if entree is not None else b"")
        return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")

    def message(self, ou):
        return self.lance(ou, "briefing", entree={"hook_event_name": "UserPromptSubmit", "prompt": "continue"})[1]

    def fin(self, ou):
        return self.lance(ou, "attente", entree={"last_assistant_message": "La retouche est faite."})


class Boite(_Bac):
    def test_un_message_arrive_au_prochain_message_une_seule_fois(self):
        self.assertNotIn("MESSAGE de", self.message(self.po), "TÉMOIN : boîte vide")
        code, s = self.lance(self.da, "dis", "PO", "le logo est prêt ; relis-le")
        self.assertEqual(code, 0, s)
        self.assertNotIn("MESSAGE de", self.message(self.da), "TÉMOIN : pas chez l'auteur")
        recu = self.message(self.po)
        self.assertIn("MESSAGE de « DA »", recu)
        self.assertIn("relis-le", recu)
        self.assertNotIn("MESSAGE de", self.message(self.po), "remis une fois")

    def test_un_message_arrive_pendant_le_tour_est_remis_a_la_fin(self):
        self.lance(self.po, "dis", "DA", "change la couleur")
        code, s = self.fin(self.da)
        self.assertEqual(code, 2, s)
        self.assertIn("change la couleur", s)
        self.assertNotIn("change la couleur", self.fin(self.da)[1])

    def test_sous_antigravity_le_debut_de_session_dit_comment_ecrire(self):
        def debut(ou):
            d = {"hookEventName": "SessionStart", "conversationId": "c", "cwd": ou, "workspacePaths": [ou]}
            return self.lance(ou, "briefing", entree=d)[1]
        self.assertIn(" dis <agent>", debut(self.da))
        self.assertNotIn(" dis <agent>", self.message(self.da), "TÉMOIN : Claude Code a sa messagerie")

    def test_la_passation_attend_la_conversation_suivante_une_fois(self):
        def ouvre(source):
            return self.lance(self.po, "briefing", entree={"hook_event_name": "SessionStart", "source": source})[1]
        self.assertNotIn("PASSATION", ouvre("startup"), "TÉMOIN : rien laissé")
        self.assertEqual(self.lance(self.po, "passation", "j'en suis au logo ; reste le menu")[0], 0)
        for autre in (self.message(self.po), self.fin(self.po)[1], ouvre("compact"), ouvre("resume")):
            self.assertNotIn("reste le menu", autre, "pas dans la conversation qui l'écrit")
        self.assertNotIn("reste le menu", self.message(self.da))
        s = ouvre("clear")
        self.assertIn("PASSATION", s)
        self.assertIn("reste le menu", s)
        self.assertNotIn("reste le menu", ouvre("startup"), "une fois")

    def test_la_passation_arrive_aussi_sous_antigravity(self):
        self.lance(self.da, "passation", "RECAP-DA-9")
        d = {"hookEventName": "SessionStart", "conversationId": "c", "cwd": self.da, "workspacePaths": [self.da]}
        self.assertIn("RECAP-DA-9", self.lance(self.da, "briefing", entree=d)[1])

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "pas de prise locale ici")
    def test_le_reveil_passe_par_la_voie_de_hud(self):
        court = tempfile.mkdtemp(prefix="h-", dir="/tmp")     # un chemin de prise tient en 104 caractères
        self.addCleanup(shutil.rmtree, court, True)
        os.makedirs(os.path.join(court, ".agent-cockpit"))
        recus, etats = [], ["reveille", "pas_antigravity"]
        srv = socket.socket(socket.AF_UNIX)
        self.addCleanup(srv.close)
        srv.bind(os.path.join(court, ".agent-cockpit", "reveil.sock"))
        srv.listen(4)

        def sert():
            for etat in etats:
                c, _ = srv.accept()
                t = b""
                while b"}" not in t:
                    t += c.recv(4096)
                recus.append(t.decode())
                corps = json.dumps({"etat": etat}).encode()
                c.sendall(b"HTTP/1.1 %s\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s"
                          % (b"200 OK" if etat == "reveille" else b"404 Not Found", len(corps), corps))
                c.close()
        threading.Thread(target=sert, daemon=True).start()
        env = dict(os.environ, HOME=court, PYTHONDONTWRITEBYTECODE="1")
        def dis():
            return subprocess.run([sys.executable, MAIN, "dis", "DA",
                                   "secret-LILAS"], cwd=self.po, env=env, capture_output=True, text=True).stdout
        self.assertIn("signal envoyé", dis())
        self.assertIn("lu à son prochain tour", dis(), "TÉMOIN : un refus de HUD ne se dit pas envoyé")
        self.assertIn("POST /reveil", recus[0])
        self.assertIn(os.path.realpath(self.da), recus[0].replace("\\/", "/"))
        self.assertNotIn("LILAS", recus[0], "le message ne passe jamais par HUD")
        numero = json.loads(recus[0].split("\r\n\r\n", 1)[1])["numero"]
        self.assertLessEqual(len(str(numero)), 12, "la vraie voie refuse au-delà (mesuré 25/12)")

    def test_temoins_destinataire_inconnu_soi_meme_et_hors_equipe(self):
        for ou, qui in ((self.da, "Zorro"), (self.da, "DA"), (self.d, "PO")):
            code, s = self.lance(ou, "dis", qui, "x")
            self.assertEqual(code, 1, s)
        self.assertFalse(os.path.isdir(os.path.join(self.d, ".claude", "harnais-boite")))

    @unittest.skipUnless(hasattr(socket, "AF_UNIX"), "pas de prise locale ici")
    def test_le_reveil_ne_vise_qu_une_session_au_repos_et_ne_porte_pas_le_message(self):
        prise = os.path.join(tempfile.mkdtemp(dir="/tmp", prefix="bt-"), "s.sock")
        self.addCleanup(shutil.rmtree, os.path.dirname(prise), True)
        ecoute = socket.socket(socket.AF_UNIX)
        self.addCleanup(ecoute.close)
        ecoute.bind(prise)
        ecoute.listen(4)
        ecoute.settimeout(1)
        fiche = os.path.join(self.d, ".claude", "sessions", "1.json")
        os.makedirs(os.path.dirname(fiche))
        for etat, attendu in (("busy", False), ("idle", True)):
            with open(fiche, "w", encoding="utf-8") as h:
                json.dump({"cwd": self.po, "status": etat, "pid": 1, "messagingSocketPath": prise}, h)
            s = self.lance(self.da, "dis", "PO", "SECRET-DU-MESSAGE")[1]
            self.assertEqual("signal envoyé" in s, attendu, s)
        c, _ = ecoute.accept()
        ligne = json.loads(c.recv(4096).decode())
        c.close()
        self.assertEqual(ligne["type"], "user")
        self.assertNotIn("SECRET", json.dumps(ligne))
        self.lance(self.da, "dis", "PO", "encore")
        c, _ = ecoute.accept()
        self.assertNotEqual(json.loads(c.recv(4096).decode()), ligne, "un signal identique serait jeté")
        c.close()


class Note(_Bac):
    """Une information s'écrit, elle ne réveille personne (29/12/2026)."""

    def setUp(self):
        super().setUp()
        self.seuls = [os.path.join(self.d, n) for n in ("Outil", "Écran")]
        autre = os.path.join(self.d, "beta", "agents", "PO")
        for d in self.seuls + [autre]:
            os.makedirs(d)
        self.inscrits(self.seuls + [self.po, self.da, autre])

    def inscrits(self, dossiers):
        f = os.path.join(self.d, ".claude", "plugins", "installed_plugins.json")
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8") as h:
            json.dump({"plugins": {"harnais@atelier": [{"projectPath": d} for d in dossiers],
                                   "autre@x": [{"projectPath": self.d}]}}, h)

    def test_une_note_hors_equipe_arrive_une_fois_au_prochain_message(self):
        outil, ecran = self.seuls
        sous = os.path.join(outil, "src")
        os.makedirs(sous)
        code, s = self.lance(sous, "note", "ecran", "la version 2 est en place")
        self.assertEqual(code, 0, s)
        self.assertIn("sans le réveiller", s)
        self.assertNotIn("NOTE de", self.message(outil), "TÉMOIN : pas chez l'auteur")
        recu = self.message(ecran)
        self.assertIn("NOTE de « Outil »", recu)
        self.assertIn("la version 2 est en place", recu)
        self.assertNotIn("NOTE de", self.message(ecran), "remise une fois")

    def test_une_note_ne_renvoie_jamais_au_travail_en_fin_de_tour(self):
        self.assertEqual(self.lance(self.po, "note", "DA", "la couleur est choisie")[0], 0)
        self.assertNotIn("la couleur est choisie", self.fin(self.da)[1])
        self.assertIn("la couleur est choisie", self.message(self.da), "TÉMOIN : elle attendait bien")

    def test_un_nom_porte_deux_fois_demande_l_equipe(self):
        code, s = self.lance(self.seuls[0], "note", "PO", "x")
        self.assertEqual(code, 1, s)
        self.assertIn("alpha/PO, beta/PO", s)
        self.assertEqual(self.lance(self.seuls[0], "note", "beta/PO", "x")[0], 0)
        self.assertEqual(self.lance(self.da, "note", "PO", "pour le mien")[0], 0, "le coéquipier d'abord")
        self.assertIn("pour le mien", self.message(self.po))

    def test_inconnu_soi_meme_ou_vide_ne_s_ecrit_pas(self):
        for qui, texte in (("Zorro", "x"), ("Outil", "x"), ("Écran", " ")):
            code, s = self.lance(self.seuls[0], "note", qui, texte)
            self.assertEqual(code, 1, s)
        self.assertFalse(os.path.isdir(os.path.join(self.d, ".claude", "harnais-boite")))


if __name__ == "__main__":
    unittest.main()
