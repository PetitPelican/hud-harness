# -*- coding: utf-8 -*-
"""Essais des 5 gardes de process d'équipe (N° 6, N° 5, N° 1, N° 13, N° 4).

Chaque garde est éprouvée sur les cas réels relevés en contre-expertise :
  · MORD sur le défaut réel ;
  · SE TAIT sur le témoin sain et sur les agents où elle n'est pas activée.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "py"))

import attente_passive
import demande_pr
import garde_commande
import priorites
import surveillance


def _charge_bash(cmd, cwd="/tmp"):
    return json.dumps({
        "tool_name": "Bash",
        "tool_input": {"command": cmd},
        "cwd": cwd,
    })


def _creer_equipe(tmp, regles_entete, priorites_md=None):
    """Crée une équipe minimale (forme Equipe) avec `fact/rules.md` et deux agents `alpha` et `beta`."""
    subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
    fact = os.path.join(tmp, "fact")
    os.makedirs(fact, exist_ok=True)
    os.makedirs(os.path.join(tmp, "workspace"), exist_ok=True)
    with open(os.path.join(fact, "base.md"), "w", encoding="utf-8") as f:
        f.write("# Base\n")
    with open(os.path.join(fact, "rules.md"), "w", encoding="utf-8") as f:
        f.write("---\n%s\n---\n\n# Règles\n" % regles_entete)
    if priorites_md is not None:
        with open(os.path.join(fact, "priorites.md"), "w", encoding="utf-8") as f:
            f.write(priorites_md)
    for nom in ("alpha", "beta"):
        ag = os.path.join(tmp, "agents", nom)
        os.makedirs(os.path.join(ag, ".claude"), exist_ok=True)
        with open(os.path.join(ag, "state.md"), "w", encoding="utf-8") as f:
            f.write("# État\n")
        with open(os.path.join(ag, "todo.md"), "w", encoding="utf-8") as f:
            f.write("# Todo\n")
    return os.path.join(tmp, "agents", "alpha"), os.path.join(tmp, "agents", "beta")


def _juge_pr(cmd, cwd, lit_pr=None, lit_commits=None, lit_ouvertes=None):
    return demande_pr.juge(
        {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd},
        lit_pr=lit_pr,
        lit_commits=lit_commits,
        lit_ouvertes=lit_ouvertes,
    )


class TestDemandePr(unittest.TestCase):
    """N° 6 (brouillon + SHA relu en commentaire + 2 parents) et N° 5 (plafond par préfixe)."""

    def setUp(self):
        self._env_backup = {
            k: os.environ.get(k) for k in list(os.environ)
            if k.startswith("HARNAIS_") or k == "CLAUDE_PROJECT_DIR"
        }
        for k in list(self._env_backup):
            os.environ.pop(k, None)

    def tearDown(self):
        for k in list(os.environ):
            if k.startswith("HARNAIS_") or k == "CLAUDE_PROJECT_DIR":
                os.environ.pop(k, None)
        for k, v in self._env_backup.items():
            if v is not None:
                os.environ[k] = v

    def test_n6_create_sans_draft_refuse_et_avec_draft_passe(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha, beta = _creer_equipe(
                tmp,
                "pr-brouillon: oui\npr-brouillon-agents: alpha\npr-label-relu: relu-qa\npr-relecteur: QA",
            )
            r = _juge_pr("gh pr create --base dev --title 'Test'", alpha)
            self.assertIsNotNone(r)
            self.assertEqual(r[0], "deny")
            self.assertIn("--draft", r[1])
            self.assertIsNone(_juge_pr("gh pr create --draft --base dev --title 'Test'", alpha))
            self.assertIsNone(_juge_pr("gh pr create -d --base dev", alpha))
            # Beta (non activé) : se tait
            self.assertIsNone(_juge_pr("gh pr create --base dev --title 'Test'", beta))

    def test_n6_ready_lie_au_sha_refuse_commit_antidate_et_accepte_merge_2_parents(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha, _ = _creer_equipe(
                tmp,
                "pr-brouillon: oui\npr-brouillon-agents: alpha\npr-label-relu: relu-qa\npr-relecteur: QA",
            )
            sha1 = "a" * 40
            sha2 = "b" * 40
            sha3 = "c" * 40

            # 1. Sans étiquette -> deny
            pr_sans_label = {
                "number": 42, "headRefName": "alpha/ecran", "baseRefName": "dev",
                "headRefOid": sha1, "labels": [], "comments": [],
            }
            r = _juge_pr("gh pr ready 42", alpha, lit_pr=lambda *_: pr_sans_label)
            self.assertEqual(r[0], "deny")
            self.assertIn("relu-qa", r[1])

            # 2. Étiquette seule sans commentaire SHA -> deny
            pr_sans_sha = dict(pr_sans_label, labels=[{"name": "relu-qa"}])
            r = _juge_pr("gh pr ready 42", alpha, lit_pr=lambda *_: pr_sans_sha)
            self.assertEqual(r[0], "deny")
            self.assertIn("commentaire", r[1])

            # 3. Étiquette + commentaire SHA == headRefOid -> passe
            pr_ok = dict(pr_sans_sha, comments=[{"body": "relu-qa " + sha1}])
            self.assertIsNone(_juge_pr("gh pr ready 42", alpha, lit_pr=lambda *_: pr_ok))

            # 4. Commit fait AVANT l'étiquette mais poussé APRÈS (headRefOid != sha1) -> deny
            pr_antidate = dict(pr_ok, headRefOid=sha2)
            commits_antidate = [
                {"sha": sha1, "parents": [{"sha": "0" * 40}], "commit": {"message": "feat: ecran"}},
                {"sha": sha2, "parents": [{"sha": sha1}], "commit": {"message": "Merge branch 'dev' into alpha/ecran"}},
            ]
            # Même avec un titre falsifié "Merge branch 'dev'", 1 seul parent -> DENY !
            r = _juge_pr("gh pr ready 42", alpha, lit_pr=lambda *_: pr_antidate, lit_commits=lambda *_: commits_antidate)
            self.assertEqual(r[0], "deny")
            self.assertIn("2 parents", r[1])

            # 5. Vraie réunion de `dev` (2 parents) après sha1 -> PASSE
            pr_merge_ok = dict(pr_ok, headRefOid=sha3)
            commits_merge_ok = [
                {"sha": sha1, "parents": [{"sha": "0" * 40}], "commit": {"message": "feat: ecran"}},
                {"sha": sha3, "parents": [{"sha": sha1}, {"sha": "d" * 40}], "commit": {"message": "Merge branch 'dev' into alpha/ecran"}},
            ]
            self.assertIsNone(_juge_pr(
                "gh pr ready 42", alpha,
                lit_pr=lambda *_: pr_merge_ok,
                lit_commits=lambda *_: commits_merge_ok,
            ))

    def test_n6_fail_open_avec_avertissement_visible_si_github_muet(self):
        import io
        os.environ["HARNAIS_PR_BROUILLON"] = "1"
        os.environ["HARNAIS_PR_LABEL_RELU"] = "relu-qa"
        r = _juge_pr("gh pr ready 99", "/tmp", lit_pr=lambda *_: None)
        self.assertIsNotNone(r)
        self.assertEqual(r[0], "warn")
        self.assertIn("non vérifiés", r[1])
        # Vérifie que main() émet `additionalContext` SANS `permissionDecision: allow`
        buf = io.StringIO()
        with mock.patch.object(demande_pr, "juge", return_value=("warn", "avertissement test")), \
             mock.patch.object(sys, "stdout", buf):
            demande_pr.main(_charge_bash("gh pr ready 99"))
        out = json.loads(buf.getvalue())["hookSpecificOutput"]
        self.assertEqual(out["additionalContext"], "avertissement test")
        self.assertNotIn("permissionDecision", out)

    def test_n5_plafond_par_prefixe_exclut_brouillons_journal_jetable_et_autres_prefixes(self):
        os.environ["HARNAIS_PR_MAX"] = "2"
        os.environ["HARNAIS_PR_EXCLUS"] = "*/journal,jetable/*"
        cible = {"number": 50, "headRefName": "io/nouveau", "baseRefName": "dev", "headRefOid": "a" * 40, "labels": [], "comments": []}
        ouvertes_ok = [
            {"number": 41, "headRefName": "io/lot-a", "isDraft": False},
            {"number": 42, "headRefName": "io/lot-b", "isDraft": True},
            {"number": 43, "headRefName": "io/journal", "isDraft": False},
            {"number": 44, "headRefName": "jetable/test", "isDraft": False},
            {"number": 45, "headRefName": "po/autre-1", "isDraft": False},
            {"number": 46, "headRefName": "po/autre-2", "isDraft": False},
        ]
        self.assertIsNone(_juge_pr("gh pr ready 50", "/tmp", lit_pr=lambda *_: cible, lit_ouvertes=lambda *_: ouvertes_ok))

        ouvertes_ko = ouvertes_ok + [{"number": 47, "headRefName": "io/lot-c", "isDraft": False}]
        r = _juge_pr("gh pr ready 50", "/tmp", lit_pr=lambda *_: cible, lit_ouvertes=lambda *_: ouvertes_ko)
        self.assertEqual(r[0], "deny")
        self.assertIn("#41", r[1])
        self.assertIn("#47", r[1])
        self.assertNotIn("#42", r[1])
        self.assertNotIn("#45", r[1])

    def test_branchement_garde_commande(self):
        os.environ["HARNAIS_PR_BROUILLON"] = "1"
        sortie, code = garde_commande.juge(_charge_bash("gh pr create --base dev --title test"))
        self.assertEqual(code, 0)
        d = json.loads(sortie)
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("--draft", d["hookSpecificOutput"]["permissionDecisionReason"])


class TestAttentePassive(unittest.TestCase):
    """N° 1 : M1 (tool_result ne coupe pas le tour) et M2 (vraies phrases OPS/PO/IO)."""

    def setUp(self):
        self._bak = os.environ.pop("HARNAIS_ATTENTE_PASSIVE", None)
        self._bak_s = os.environ.pop("HARNAIS_SURVEILLANCE", None)

    def tearDown(self):
        for k, v in (("HARNAIS_ATTENTE_PASSIVE", self._bak), ("HARNAIS_SURVEILLANCE", self._bak_s)):
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)

    def test_m2_mord_sur_vraies_phrases_ops_po_io(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo = "- [>] 1. Attendre CI\n- [ ] Corriger la mise en page du profil\n"
        vraies_attentes = (
            "Contrôles de la branche en cours.",
            "La branche des droits est envoyée ; ses contrôles GitHub tournent (environ 20 à 30 minutes), puis je fusionne au vert.",
            "La demande 116 attend ses contrôles GitHub.",
            "La 134 et la 130 attendent encore la file des contrôles GitHub ; je fusionnerai au vert.",
            "Le lot de vitesse est envoyé et attend la relecture de QA. Deux demandes attendent encore leur dernier contrôle.",
            "Je la rejoue après la vérification en cours. Rien ne t'attend.",
        )
        for msg in vraies_attentes:
            r = attente_passive.garde("/tmp", msg, todo)
            self.assertIsNotNone(r, "Devait mordre sur : %s" % msg)

    def test_m1_travail_de_fond_traverse_les_tool_result_claude(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo = "- [ ] Tâche libre faisable tout de suite\n"
        msg = "La demande 116 attend ses contrôles GitHub."
        # Transcript réaliste Claude : user -> assistant(Monitor) -> user(tool_result) -> assistant(end_turn)
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "vérifie la PR 116"}}) + "\n")
            f.write(json.dumps({
                "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "Monitor", "input": {"command": "gh pr checks 116"}}]},
            }) + "\n")
            f.write(json.dumps({
                "type": "user",
                "message": {"content": [{"type": "tool_result", "tool_use_id": "tu_1", "content": "started"}]},
            }) + "\n")
            f.write(json.dumps({
                "type": "assistant",
                "message": {"content": [{"type": "text", "text": msg}], "stop_reason": "end_turn"},
            }) + "\n")
            tp = f.name
        try:
            self.assertTrue(attente_passive.travail_de_fond_dans_tour(tp))
            self.assertIsNone(attente_passive.garde("/tmp", msg, todo, transcript_path=tp))
        finally:
            os.remove(tp)

    def test_se_tait_sur_fin_normale_et_taches_non_libres(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo_bloque = (
            "- [ ] @user Valider ?\n"
            "- [ ] Essais Android, quand le lot 1.12 a fini.\n"
            "- [ ] M2, aucun iPhone sur PROD avant les migrations\n"
            "- [ ] 3.15 — avec O3.3 (OPS)\n"
        )
        self.assertIsNone(attente_passive.garde("/tmp", "La demande 116 attend ses contrôles GitHub.", todo_bloque))
        self.assertIsNone(attente_passive.garde("/tmp", "C'est corrigé et vérifié, 12/12 verts.", "- [ ] Tâche libre\n"))


class TestSurveillance(unittest.TestCase):
    """N° 13 : M3 (interrupteur par agent, même session_id sur resume, multi, effacement fin normale)."""

    def setUp(self):
        self._bak = os.environ.pop("HARNAIS_SURVEILLANCE", None)
        self._bak_dir = os.environ.pop("CLAUDE_PROJECT_DIR", None)

    def tearDown(self):
        for k, v in (("HARNAIS_SURVEILLANCE", self._bak), ("CLAUDE_PROJECT_DIR", self._bak_dir)):
            if v is not None:
                os.environ[k] = v
            else:
                os.environ.pop(k, None)

    def test_m3_interrupteur_par_agent_et_resume_meme_session_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha, beta = _creer_equipe(tmp, "surveillance: oui\nsurveillance-agents: alpha")
            with mock.patch.object(surveillance.socle, "socle", return_value=tmp):
                # Beta (non activé) -> totalement silencieux
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Monitor", "tool_use_id": "m0",
                    "tool_input": {"command": "gh run watch 1"}, "cwd": beta, "session_id": "S0",
                }))
                self.assertIsNone(surveillance.au_demarrage(beta, "S0", source="resume"))

                # Alpha (activé) : deux surveillances simultanées
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Monitor", "tool_use_id": "m1",
                    "tool_input": {"command": "gh run watch 10"}, "cwd": alpha, "session_id": "AAA",
                }))
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Bash", "tool_use_id": "m2",
                    "tool_input": {"command": "gh pr checks 20 --watch", "run_in_background": True},
                    "cwd": alpha, "session_id": "AAA",
                }))
                # Compact -> se tait (le même processus continue)
                self.assertIsNone(surveillance.au_demarrage(alpha, "AAA", source="compact"))
                # Reprise HUD avec le MÊME session_id -> ALERTE sur les 2 surveillances !
                alerte = surveillance.au_demarrage(alpha, "AAA", source="resume")
                self.assertIsNotNone(alerte)
                self.assertIn("2 surveillances", alerte)
                self.assertIn("gh run watch 10", alerte)
                self.assertIn("gh pr checks 20 --watch", alerte)
                # Nettoyé ensuite -> se tait
                self.assertIsNone(surveillance.au_demarrage(alpha, "AAA", source="resume"))

    def test_m3_commande_synchrone_non_enregistree_et_fin_normale_effacee(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["HARNAIS_SURVEILLANCE"] = "1"
            ancre = os.path.join(tmp, "agents", "alpha")
            os.makedirs(ancre, exist_ok=True)
            with mock.patch.object(surveillance.socle, "socle", return_value=tmp):
                # Commande synchrone (--watch sans run_in_background) -> déjà finie à PostToolUse
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Bash", "tool_use_id": "sync1",
                    "tool_input": {"command": "gh pr checks 5 --watch"}, "cwd": ancre, "session_id": "S1",
                }))
                self.assertIsNone(surveillance.au_demarrage(ancre, "S2", source="startup"))

                # Surveillance de fond qui se termine normalement (uniquement son <tool-use-id>)
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Monitor", "tool_use_id": "toolu_bg1",
                    "tool_input": {"command": "gh run watch 99"}, "cwd": ancre, "session_id": "S1",
                }))
                surveillance.apres_outil(json.dumps({
                    "tool_name": "Monitor", "tool_use_id": "toolu_bg2",
                    "tool_input": {"command": "gh run watch 100"}, "cwd": ancre, "session_id": "S1",
                }))
                tp = os.path.join(tmp, "t.jsonl")
                # 1. Vieille notification (toolu_old) ne vide AUCUNE des deux nouvelles
                with open(tp, "w", encoding="utf-8") as f:
                    f.write("<task-notification><tool-use-id>toolu_old</tool-use-id></task-notification>\n")
                surveillance.nettoie_terminees(ancre, tp)
                self.assertEqual(len(surveillance._lit_liste(surveillance._fichier(ancre))), 2)

                # 2. Fin de toolu_bg1 uniquement -> toolu_bg2 reste vivante !
                with open(tp, "a", encoding="utf-8") as f:
                    f.write("<task-notification><tool-use-id>toolu_bg1</tool-use-id></task-notification>\n")
                surveillance.nettoie_terminees(ancre, tp)
                restantes = surveillance._lit_liste(surveillance._fichier(ancre))
                self.assertEqual(len(restantes), 1)
                self.assertEqual(restantes[0]["cle"], "toolu_bg2")

                # 3. TaskStop ciblé sur toolu_bg2 -> vide proprement, plus d'alerte
                surveillance.apres_outil(json.dumps({
                    "tool_name": "TaskStop",
                    "tool_input": {"task_id": "toolu_bg2"}, "cwd": ancre, "session_id": "S1",
                }))
                self.assertIsNone(surveillance.au_demarrage(ancre, "S2", source="startup"))


class TestPriorites(unittest.TestCase):
    """N° 4 : récitation au briefing + garde Stop sans contredire N° 1."""

    def test_briefing_et_garde_stop_sans_contredire_n1(self):
        with tempfile.TemporaryDirectory() as tmp:
            prio_active = "## alpha\n1. [>] Finaliser connexion OAuth\n2. [ ] Refaire les icones accueil\n"
            alpha, _ = _creer_equipe(tmp, "pr-brouillon: non", priorites_md=prio_active)
            self.assertEqual(priorites.ligne_briefing(alpha), "priorite: #1 Finaliser connexion OAuth")
            self.assertIsNone(priorites.garde_stop(alpha, "- [>] Finaliser connexion OAuth", "Avancement fait."))
            r = priorites.garde_stop(alpha, "- [>] Refaire les icones accueil", "J'ai refait les icones.")
            self.assertIsNotNone(r)
            self.assertIn("priorité #2", r)
            prio_att = "## alpha\n1. [~] Finaliser connexion OAuth (en attente CI)\n2. [ ] Refaire les icones accueil\n"
            with open(os.path.join(tmp, "fact", "priorites.md"), "w", encoding="utf-8") as f:
                f.write(prio_att)
            self.assertIn("(en attente) -> #2", priorites.ligne_briefing(alpha))
            self.assertIsNone(priorites.garde_stop(alpha, "- [>] Refaire les icones accueil", "J'ai refait les icones."))


if __name__ == "__main__":
    unittest.main()
