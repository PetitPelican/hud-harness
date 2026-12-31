# -*- coding: utf-8 -*-
"""Essais des 5 gardes de process d'équipe (N° 6, N° 5, N° 1, N° 13, N° 4).

Chaque garde est éprouvée dans les deux sens :
  · MORD sur le défaut réel ;
  · SE TAIT sur le témoin sain et sur les agents où elle n'est pas activée.
"""
import io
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


def _juge_pr(cmd, cwd, lit_pr=None, lit_date_label=None, lit_ouvertes=None):
    return demande_pr.juge(
        {"tool_name": "Bash", "tool_input": {"command": cmd}, "cwd": cwd},
        lit_pr=lit_pr,
        lit_date_label=lit_date_label,
        lit_ouvertes=lit_ouvertes,
    )


class TestDemandePr(unittest.TestCase):
    """N° 6 (brouillon + label relu par commit) et N° 5 (plafond par préfixe)."""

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
            # Alpha : mord sans --draft
            r = _juge_pr("gh pr create --base dev --title 'Test'", alpha)
            self.assertIsNotNone(r)
            self.assertIn("--draft", r)
            # Alpha : se tait avec --draft
            self.assertIsNone(_juge_pr("gh pr create --draft --base dev --title 'Test'", alpha))
            self.assertIsNone(_juge_pr("gh pr create -d --base dev", alpha))
            # Beta (non activé) : se tait même sans --draft
            self.assertIsNone(_juge_pr("gh pr create --base dev --title 'Test'", beta))

    def test_n6_ready_label_et_invalidation_commit_vs_merge_dev(self):
        with tempfile.TemporaryDirectory() as tmp:
            alpha, _ = _creer_equipe(
                tmp,
                "pr-brouillon: oui\npr-brouillon-agents: alpha\npr-label-relu: relu-qa\npr-relecteur: QA",
            )
            pr_sans_label = {
                "number": 42,
                "headRefName": "alpha/ecran",
                "baseRefName": "dev",
                "labels": [],
                "commits": [{"oid": "aaa11111", "committedDate": "2026-12-31T10:00:00Z", "messageHeadline": "feat: ecran"}],
            }
            r = _juge_pr("gh pr ready 42", alpha, lit_pr=lambda *_: pr_sans_label)
            self.assertIsNotNone(r)
            self.assertIn("relu-qa", r)
            self.assertIn("QA", r)  # mentionne la sortie de secours si relecteur muet

            # Avec label posé à 11:00, dernier commit à 10:00 -> passe
            pr_ok = dict(pr_sans_label, labels=[{"name": "relu-qa"}])
            self.assertIsNone(_juge_pr(
                "gh pr ready 42", alpha,
                lit_pr=lambda *_: pr_ok,
                lit_date_label=lambda *_: "2026-12-31T11:00:00Z",
            ))

            # Nouveau commit de code à 12:00 après label 11:00 -> refus
            pr_invalide = dict(pr_ok, commits=[
                {"oid": "aaa11111", "committedDate": "2026-12-31T10:00:00Z", "messageHeadline": "feat: ecran"},
                {"oid": "bbb22222", "committedDate": "2026-12-31T12:00:00Z", "messageHeadline": "fix: retouche"},
            ])
            r = _juge_pr(
                "gh pr ready 42", alpha,
                lit_pr=lambda *_: pr_invalide,
                lit_date_label=lambda *_: "2026-12-31T11:00:00Z",
            )
            self.assertIsNotNone(r)
            self.assertIn("bbb22222", r)

            # Simple réunion de `dev` après label 11:00 -> passe
            pr_merge_dev = dict(pr_ok, commits=[
                {"oid": "aaa11111", "committedDate": "2026-12-31T10:00:00Z", "messageHeadline": "feat: ecran"},
                {"oid": "ccc33333", "committedDate": "2026-12-31T12:00:00Z", "messageHeadline": "Merge branch 'dev' into alpha/ecran"},
            ])
            self.assertIsNone(_juge_pr(
                "gh pr ready 42", alpha,
                lit_pr=lambda *_: pr_merge_dev,
                lit_date_label=lambda *_: "2026-12-31T11:00:00Z",
            ))

    def test_n6_fail_open_si_github_muet(self):
        os.environ["HARNAIS_PR_BROUILLON"] = "1"
        os.environ["HARNAIS_PR_LABEL_RELU"] = "relu-qa"
        self.assertIsNone(_juge_pr("gh pr ready 99", "/tmp", lit_pr=lambda *_: None))

    def test_n5_plafond_par_prefixe_exclut_brouillons_journal_jetable_et_autres_prefixes(self):
        os.environ["HARNAIS_PR_MAX"] = "2"
        os.environ["HARNAIS_PR_EXCLUS"] = "*/journal,jetable/*"
        cible = {
            "number": 50,
            "headRefName": "io/nouveau",
            "baseRefName": "dev",
            "labels": [],
            "commits": [],
        }
        # 1 prête io/ + 1 brouillon io/ + 1 io/journal + 1 jetable/x + 2 prêtes po/ -> seulement 1 comptée -> PASSE
        ouvertes_ok = [
            {"number": 41, "headRefName": "io/lot-a", "isDraft": False},
            {"number": 42, "headRefName": "io/lot-b", "isDraft": True},
            {"number": 43, "headRefName": "io/journal", "isDraft": False},
            {"number": 44, "headRefName": "jetable/test", "isDraft": False},
            {"number": 45, "headRefName": "po/autre-1", "isDraft": False},
            {"number": 46, "headRefName": "po/autre-2", "isDraft": False},
        ]
        self.assertIsNone(_juge_pr(
            "gh pr ready 50", "/tmp",
            lit_pr=lambda *_: cible,
            lit_ouvertes=lambda *_: ouvertes_ok,
        ))

        # 2 prêtes io/ -> REFUSE en citant #41 et #47
        ouvertes_ko = ouvertes_ok + [{"number": 47, "headRefName": "io/lot-c", "isDraft": False}]
        r = _juge_pr(
            "gh pr ready 50", "/tmp",
            lit_pr=lambda *_: cible,
            lit_ouvertes=lambda *_: ouvertes_ko,
        )
        self.assertIsNotNone(r)
        self.assertIn("#41", r)
        self.assertIn("#47", r)
        self.assertNotIn("#42", r)
        self.assertNotIn("#45", r)

    def test_branchement_garde_commande(self):
        os.environ["HARNAIS_PR_BROUILLON"] = "1"
        sortie, code = garde_commande.juge(_charge_bash("gh pr create --base dev --title test"))
        self.assertEqual(code, 0)
        d = json.loads(sortie)
        self.assertEqual(d["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("--draft", d["hookSpecificOutput"]["permissionDecisionReason"])


class TestAttentePassive(unittest.TestCase):
    """N° 1 : renvoi sur attente passive réelle + témoins des deux sens."""

    def setUp(self):
        self._bak = os.environ.pop("HARNAIS_ATTENTE_PASSIVE", None)

    def tearDown(self):
        if self._bak is not None:
            os.environ["HARNAIS_ATTENTE_PASSIVE"] = self._bak
        else:
            os.environ.pop("HARNAIS_ATTENTE_PASSIVE", None)

    def test_mord_sur_attente_passive_avec_tache_libre(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo = "- [>] 1. Attendre CI PR #12\n- [ ] Corriger la mise en page du profil\n"
        for msg in (
            "Les contrôles CI tournent sur la PR #12, je reviens dès que c'est vert.",
            "J'attends le retour de la CI avant d'enchaîner.",
            "Build en cours, on enchaîne une fois terminé.",
        ):
            r = attente_passive.garde("/tmp", msg, todo)
            self.assertIsNotNone(r, "Devait mordre sur : %s" % msg)
            self.assertIn("Corriger la mise en page du profil", r)

    def test_se_tait_si_taches_gelees_bloquees_ou_user(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo = (
            "- [ ] @user Valider le choix ?\n"
            "- [ ] Tâche gelée en attente de QA\n"
            "- [ ] Déploiement après la fusion de dev\n"
            "- [ ] Vérifier le site ?constat\n"
        )
        msg = "Les contrôles CI tournent, je reviens dès que c'est vert."
        self.assertIsNone(attente_passive.garde("/tmp", msg, todo))

    def test_se_tait_si_monitor_ou_fond_dans_tour_ou_boutons(self):
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        todo = "- [ ] Tâche libre faisable tout de suite\n"
        msg = "J'attends le retour de la CI."
        # Boutons posés -> se tait
        self.assertIsNone(attente_passive.garde("/tmp", msg, todo, boutons_poses=True))
        # Monitor lancé dans le tour courant -> se tait
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False, encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "lance"}}) + "\n")
            f.write(json.dumps({
                "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "Monitor", "input": {"command": "gh pr checks"}}]},
            }) + "\n")
            tp = f.name
        try:
            self.assertIsNone(attente_passive.garde("/tmp", msg, todo, transcript_path=tp))
        finally:
            os.remove(tp)

    def test_se_tait_sur_fin_de_tour_normale_ou_agent_inactif(self):
        todo = "- [ ] Tâche libre suivante\n"
        # Inactif -> se tait même sur attente passive
        self.assertIsNone(attente_passive.garde("/tmp", "J'attends la CI.", todo))
        # Actif mais message normal -> se tait
        os.environ["HARNAIS_ATTENTE_PASSIVE"] = "1"
        self.assertIsNone(attente_passive.garde("/tmp", "C'est corrigé et vérifié, 12/12 verts.", todo))


class TestSurveillance(unittest.TestCase):
    """N° 13 : détection d'une surveillance interrompue par une relance."""

    def test_monitor_et_watch_enregistres_puis_signales_a_la_relance(self):
        with tempfile.TemporaryDirectory() as tmp:
            ancre = os.path.join(tmp, "agents", "alpha")
            os.makedirs(ancre, exist_ok=True)
            with mock.patch.object(surveillance.socle, "socle", return_value=tmp):
                # 1. Monitor enregistré
                entree_mon = json.dumps({
                    "tool_name": "Monitor",
                    "tool_input": {"command": "gh pr checks 42"},
                    "cwd": ancre,
                    "session_id": "sess-1",
                })
                surveillance.apres_outil(entree_mon)
                # Même session -> se tait
                self.assertIsNone(surveillance.au_demarrage(ancre, "sess-1"))
                # Nouvelle session -> mord et nettoie
                alerte = surveillance.au_demarrage(ancre, "sess-2")
                self.assertIsNotNone(alerte)
                self.assertIn("gh pr checks 42", alerte)
                # Second appel -> nettoyé, se tait
                self.assertIsNone(surveillance.au_demarrage(ancre, "sess-3"))

                # 2. Commande de fond CI enregistrée aussi
                entree_bg = json.dumps({
                    "tool_name": "Bash",
                    "tool_input": {"command": "gh pr checks 77 --watch", "run_in_background": True},
                    "cwd": ancre,
                    "session_id": "sess-3",
                })
                surveillance.apres_outil(entree_bg)
                alerte2 = surveillance.au_demarrage(ancre, "sess-4")
                self.assertIsNotNone(alerte2)
                self.assertIn("gh pr checks 77 --watch", alerte2)


class TestPriorites(unittest.TestCase):
    """N° 4 : récitation au briefing + garde Stop sans contredire N° 1."""

    def test_briefing_et_garde_stop_sans_contredire_n1(self):
        with tempfile.TemporaryDirectory() as tmp:
            prio_active = "## alpha\n1. [>] Finaliser connexion OAuth\n2. [ ] Refaire les icones accueil\n"
            alpha, _ = _creer_equipe(tmp, "pr-brouillon: non", priorites_md=prio_active)
            # Briefing récite #1
            self.assertEqual(priorites.ligne_briefing(alpha), "priorite: #1 Finaliser connexion OAuth")
            # Travaille sur #1 -> se tait
            self.assertIsNone(priorites.garde_stop(alpha, "- [>] Finaliser connexion OAuth", "Avancement fait."))
            # Dérive sur #2 alors que #1 n'est pas en attente -> mord
            r = priorites.garde_stop(alpha, "- [>] Refaire les icones accueil", "J'ai refait les icones.")
            self.assertIsNotNone(r)
            self.assertIn("priorité #2", r)
            # Si #1 est marqué en attente `[~]` -> AUCUN renvoi (cohérent avec N° 1)
            prio_att = "## alpha\n1. [~] Finaliser connexion OAuth (en attente CI)\n2. [ ] Refaire les icones accueil\n"
            with open(os.path.join(tmp, "fact", "priorites.md"), "w", encoding="utf-8") as f:
                f.write(prio_att)
            self.assertIn("(en attente) -> #2", priorites.ligne_briefing(alpha))
            self.assertIsNone(priorites.garde_stop(alpha, "- [>] Refaire les icones accueil", "J'ai refait les icones."))


if __name__ == "__main__":
    unittest.main()
