# -*- coding: utf-8 -*-
"""`harnais profil` (1.4.0) : un agent en place change de fiche. L'aperçu n'écrit rien,
la pose est tout ou rien, l'annulation revient à l'octet, et ce qui est propre à
l'agent ne bouge jamais."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "py"))
import outils  # noqa: E402
import profil  # noqa: E402

PY = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "py"))
DEV = """---
profil: dev
titre: Dev — un produit   # commentaire
modele: opus[1m]
effort: high
classe: executants
fenetre-compactage: 250000   # visée
outils: [navigateur, sous-agents]
competences:
  - lib/skills/commun
  - lib/skills/ecran
env:
  COULEUR: bleu
---

# Profil Dev
"""
QA = """---
profil: qa
titre: QA — qualité
modele: opus[1m]
effort: xhigh
classe: conseillers
fenetre-compactage: 400000
outils: [pages publiées, sous-agents]
competences:
  - lib/skills/commun
  - lib/skills/plan
  - lib/skills/perdu
competences-atelier:
  - competences/audit
sous-agents: [agents/audit]
env: {}
---

# Profil QA
"""
VIZ = "---\nprofil: viz\ntitre: VIZ\noutils: []\nenv:\n  HARNAIS_PROFIL: expert\n---\n\n# VIZ\n"
CONSIGNES = ("# Appli\r\n\r\n@~/Atelier/claude-profils/dev.md\r\n@~/Agentic/claude-profils/dev.md\r\n\r\n"
             "Tu es Appli, le développeur des écrans.\r\nLa base est en lecture.\r\n")


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.maison = os.path.realpath(t.name)
        self.fiches = os.path.join(self.maison, "Atelier", "claude-profils")
        self.agent = os.path.join(self.maison, "Atelier", "Appli")
        self.transcripts = os.path.join(self.maison, "transcripts")
        env = mock.patch.dict(os.environ, {"HOME": self.maison, "USERPROFILE": self.maison,
                                           "HARNAIS_TRANSCRIPTS": self.transcripts})
        env.start()
        self.addCleanup(env.stop)
        for n, t in (("dev", DEV), ("qa", QA), ("viz", VIZ)):
            self.ecris(os.path.join(self.fiches, n + ".md"), t)
        for n in ("commun", "ecran", "plan"):
            self.ecris(self.biblio(n, "SKILL.md"), n)
        self.ecris(os.path.join(self.fiches, "competences", "audit", "SKILL.md"), "audit")
        self.ecris(os.path.join(self.fiches, "agents", "audit", "secu.md"), "expert\n")
        self.ecris(self.chez("CLAUDE.md"), CONSIGNES)
        self.reglages({"permissions": {"allow": ["Read"], "deny": ["Bash(rm *)", "Artifact"]},
                       "env": {"COULEUR": "bleu", "A_MOI": "1"}, "enabledPlugins": {"x": True}})
        for n in ("commun", "ecran"):
            self.lie(n, self.biblio(n))
        self.ecris(self.chez("competences", "projet", "SKILL.md"), "à moi")
        self.lie("projet", self.chez("competences", "projet"))
        self.ecris(self.chez("brain", "mind", "todo.md"), "todo\n")
        self.ecris(self.chez("brain", "fact", "base.md"), "---\ncap: essai\n---\n")
        self.ecris(self.chez("brain", "mind", "state.md"), "---\nmaj: 2026-12-29\n---\n# État\n")

    def biblio(self, n, *p):
        return os.path.join(self.maison, ".claude-competences", "lib", "skills", n, *p)

    def chez(self, *p):
        return os.path.join(self.agent, *p)

    def ecris(self, f, texte):
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "w", encoding="utf-8", newline="") as h:
            h.write(texte)

    def lis(self, f):
        with open(f, encoding="utf-8", newline="") as h:
            return h.read()

    def reglages(self, v=None):
        f = self.chez(".claude", "settings.json")
        if v is not None:
            self.ecris(f, json.dumps(v, indent=2) + "\n")
        return json.loads(self.lis(f))

    def lie(self, nom, cible):
        os.makedirs(self.chez(".claude", "skills"), exist_ok=True)
        profil._lie(cible, self.chez(".claude", "skills", nom))

    def savoirs(self):
        return sorted(os.listdir(self.chez(".claude", "skills")))

    def photo(self):
        """Tout l'agent, à l'octet : fichiers, et liens par leur cible."""
        vu = {}
        for d, sous, fichiers in os.walk(self.agent):
            for n in list(sous):
                p = os.path.join(d, n)
                if profil._cible(p) is not None:
                    vu[os.path.relpath(p, self.agent)] = os.path.realpath(p)
                    sous.remove(n)
            for n in fichiers:
                p = os.path.join(d, n)
                with open(p, "rb") as h:
                    vu[os.path.relpath(p, self.agent)] = h.read()
        return vu

    def joue(self, *args):
        o, e = io.StringIO(), io.StringIO()
        with redirect_stdout(o), redirect_stderr(e):
            code = profil.main([self.agent] + list(args) + ["--json"])
        self.assertEqual(o.getvalue().count("\n"), 1, "une seule ligne JSON")
        r = json.loads(o.getvalue())
        self.assertEqual(code, 0 if r["ok"] else 1)
        return r

    def passe(self, vers="qa"):
        r = self.joue("--vers", vers, "--go", "--empreinte", self.joue("--vers", vers)["empreinte"])
        self.assertTrue(r["ok"], r["message"])
        return r

    def refuse(self, code, *args):
        avant = self.photo()
        r = self.joue(*args)
        self.assertEqual((r["ok"], r["code"]), (False, code), r)
        self.assertTrue(r["message"])
        self.assertEqual(self.photo(), avant, "un refus n'écrit rien")
        return r


class Apercu(Base):
    def test_l_apercu_dit_tout_et_n_ecrit_rien(self):
        avant = self.photo()
        r = self.joue("--vers", "qa")
        self.assertEqual(self.photo(), avant)
        self.assertEqual((r["avant"], r["apres"], r["go"], r["annulable"], r["redemarrage"]),
                         ("dev", "qa", False, False, False))
        self.assertEqual(r["fiche"], {"titre": "QA — qualité", "modele": "opus[1m]", "effort": "xhigh",
                                      "classe": "conseillers", "fenetre": 400000})
        self.assertEqual(r["savoirs"], {"ajoutes": ["audit", "plan"], "retires": ["ecran"],
                                        "gardes": ["commun", "projet"], "absents": ["perdu"]})
        self.assertEqual(r["sous_agents"], {"ajoutes": ["secu"], "retires": []})
        self.assertEqual(r["variables"], {"ajoutees": [], "retirees": ["COULEUR"]})
        self.assertIn("mcp__Claude_Browser", r["outils"]["refuses"])
        self.assertIn("Artifact", r["outils"]["ouverts"])

    def test_la_phrase_de_role_est_montree(self):
        r = self.joue("--vers", "qa")
        self.assertEqual(r["a_relire"], [{"fichier": "CLAUDE.md", "ligne": 4,
                                          "texte": "Tu es Appli, le développeur des écrans."}])

    def test_un_metier_recopie_dans_les_regles_est_montre(self):
        self.ecris(self.chez(".claude", "rules", "metier-dev.md"), "# Ancien métier\n")
        self.assertIn({"fichier": ".claude/rules/metier-dev.md", "ligne": 1, "texte": "# Ancien métier"},
                      self.joue("--vers", "qa")["a_relire"])

    def test_un_outil_appele_recemment_reste_ouvert(self):
        d = os.path.join(self.transcripts, profil.socle.cle_memoire(self.agent))
        ligne = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                 "message": {"content": [{"type": "tool_use", "name": "mcp__Claude_Browser__clic"}]}}
        self.ecris(os.path.join(d, "a.jsonl"), json.dumps(ligne, separators=(",", ":")) + "\n")
        r = self.joue("--vers", "qa")
        self.assertEqual(r["outils"]["gardes_recents"], ["mcp__Claude_Browser"])
        self.assertNotIn("mcp__Claude_Browser", r["outils"]["refuses"])

    def test_l_etat_sans_geste(self):
        r = self.joue()
        self.assertEqual((r["ok"], r["avant"], r["apres"], r["copie"]), (True, "dev", None, None))


class Pose(Base):
    def test_la_pose_fait_ce_que_l_apercu_a_montre(self):
        r = self.passe()
        self.assertEqual((r["go"], r["annulable"], r["redemarrage"], r["copie"]), (True, True, True, "a_jour"))
        self.assertEqual(self.savoirs(), ["audit", "commun", "plan", "projet"])
        self.assertEqual(self.lis(self.chez(".claude", "skills", "plan", "SKILL.md")), "plan")
        self.assertEqual(self.lis(self.chez(".claude", "agents", "secu.md")), "expert\n")
        v = self.reglages()
        self.assertEqual((v["env"], v["enabledPlugins"], v["permissions"]["allow"]),
                         ({"A_MOI": "1"}, {"x": True}, ["Read"]))
        self.assertIn("Bash(rm *)", v["permissions"]["deny"])
        self.assertNotIn("Artifact", v["permissions"]["deny"])
        self.assertEqual(self.lis(self.chez("CLAUDE.md")),
                         "# Appli\r\n\r\n\r\nTu es Appli, le développeur des écrans.\r\nLa base est en lecture.\r\n")
        self.assertEqual(self.lis(self.chez("brain", "mind", "todo.md")), "todo\n")

    def test_la_copie_garde_l_en_tete_en_tete_et_dit_sa_source(self):
        self.passe()
        t = self.lis(self.chez(profil.COPIE))
        self.assertTrue(t.startswith("---\nprofil: qa\n"))
        self.assertIn("source : ~/Atelier/claude-profils/qa.md", t)
        self.assertIn("# Profil QA", t)

    def test_la_preuve_est_relue(self):
        self.passe()
        self.assertEqual(self.joue()["avant"], "qa")
        self.assertEqual(outils.fiches_de(self.agent), [os.path.join(self.fiches, "qa.md")])

    def test_le_retour_vers_dev(self):
        self.passe()
        r = self.passe("dev")
        self.assertEqual((r["avant"], r["apres"]), ("qa", "dev"))
        self.assertEqual(self.savoirs(), ["commun", "ecran", "projet"])
        self.assertFalse(os.path.exists(self.chez(".claude", "agents", "secu.md")))
        self.assertEqual(self.reglages()["env"], {"A_MOI": "1", "COULEUR": "bleu"})

    def test_le_meme_profil_pose_la_copie_puis_ne_fait_plus_rien(self):
        self.passe("dev")
        self.assertEqual(self.joue()["copie"], "a_jour")
        avant = self.photo()
        self.passe("dev")
        self.assertEqual(self.photo(), avant)

    def test_deux_fiches_citees_n_en_font_plus_qu_une(self):
        self.ecris(self.chez("CLAUDE.md"), "Ton métier : `~/Atelier/claude-profils/dev.md` (sauf mobile) et `qa.md`.\n")
        self.assertEqual(self.joue("--vers", "qa")["avant"], "dev+qa")
        self.passe()
        self.assertEqual(self.joue()["avant"], "qa")

    def test_un_complement_d_equipe_n_est_pas_un_profil(self):
        self.ecris(os.path.join(self.fiches, "ecrire.md"), "---\nprofil: ecrire\ntitre: Complément\n---\n")
        cite = "Pilote : `~/Atelier/claude-profils/ecrire.md`.\r\n"
        self.ecris(self.chez("CLAUDE.md"), CONSIGNES + cite)
        self.assertEqual(self.passe()["avant"], "dev")
        self.assertIn(cite, self.lis(self.chez("CLAUDE.md")))

    def test_un_savoir_faire_de_l_agent_portant_un_nom_de_la_fiche_reste_le_sien(self):
        self.ecris(self.chez(".claude", "skills", "plan", "SKILL.md"), "le mien")
        r = self.passe()
        self.assertIn("plan", r["savoirs"]["gardes"])
        self.assertEqual(self.lis(self.chez(".claude", "skills", "plan", "SKILL.md")), "le mien")
        self.passe("dev")
        self.assertEqual(self.lis(self.chez(".claude", "skills", "plan", "SKILL.md")), "le mien")

    def test_un_sous_agent_retouche_reste(self):
        self.passe()
        self.ecris(self.chez(".claude", "agents", "secu.md"), "retouché\n")
        self.passe("dev")
        self.assertEqual(self.lis(self.chez(".claude", "agents", "secu.md")), "retouché\n")


class Refuse(Base):
    def test_profil_inconnu(self):
        self.refuse("profil_inconnu", "--vers", "pilote")
        self.refuse("profil_inconnu", "--vers", "../claude-profils/qa")

    def test_dossier_invalide(self):
        self.agent = os.path.join(self.maison, "Atelier", "vide")
        os.makedirs(self.agent)
        self.refuse("dossier_invalide", "--vers", "qa")

    def test_memoire_expert_dans_les_deux_sens(self):
        self.refuse("memoire_expert", "--vers", "viz")
        self.reglages({"env": {"HARNAIS_PROFIL": "expert"}})
        self.refuse("memoire_expert", "--vers", "qa")
        self.assertTrue(self.joue("--vers", "viz")["ok"])

    def test_reglages_illisibles(self):
        self.ecris(self.chez(".claude", "settings.json"), "{ pas du json")
        self.refuse("reglages_illisibles", "--vers", "qa")

    def test_sans_empreinte_ou_avec_une_empreinte_d_hier(self):
        e = self.joue("--vers", "qa")["empreinte"]
        self.refuse("apercu_perime", "--vers", "qa", "--go")
        self.ecris(self.chez("CLAUDE.md"), CONSIGNES + "Une ligne de plus.\r\n")
        # la ligne neuve compte : l'écriture l'aurait portée sans qu'elle ait été montrée
        self.refuse("apercu_perime", "--vers", "qa", "--go", "--empreinte", e)

    def test_agent_au_travail_sauf_si_l_appelant_l_a_arrete(self):
        f = os.path.join(self.transcripts, profil.socle.cle_memoire(self.agent), "a.jsonl")
        self.ecris(f, "{}\n")
        e = self.joue("--vers", "qa")["empreinte"]
        self.refuse("agent_au_travail", "--vers", "qa", "--go", "--empreinte", e)
        self.assertTrue(self.joue("--vers", "qa", "--go", "--empreinte", e, "--agent-arrete")["ok"])

    def test_un_agent_au_repos_passe(self):
        f = os.path.join(self.transcripts, profil.socle.cle_memoire(self.agent), "a.jsonl")
        self.ecris(f, "{}\n")
        os.utime(f, (time.time() - 600,) * 2)
        self.passe()

    def test_une_copie_corrigee_a_la_main_n_est_pas_ecrasee(self):
        self.passe()
        f = self.chez(profil.COPIE)
        self.ecris(f, self.lis(f) + "ma correction\n")
        self.assertEqual(self.joue()["copie"], "modifiee")
        self.refuse("modifie_depuis", "--vers", "dev")

    def test_une_pose_ratee_remet_tout(self):
        e = self.joue("--vers", "qa")["empreinte"]
        vrai = profil._mets

        def casse(p, etat):
            if p.endswith("profil.md") and etat:
                raise OSError("disque plein")
            vrai(p, etat)
        with mock.patch.object(profil, "_mets", casse):
            r = self.refuse("echec_pose", "--vers", "qa", "--go", "--empreinte", e)
        self.assertIn("a été remis", r["message"])
        self.assertFalse(r["annulable"])

    def test_deux_gestes_ou_une_option_inconnue(self):
        for args in (["--vers", "qa", "--annule"], ["--vers"], ["--force"], ["autre"]):
            with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
                self.assertEqual(profil.main([self.agent] + args), 2, args)


class Annule(Base):
    def test_l_annulation_revient_a_l_octet(self):
        avant = self.photo()
        self.passe()
        self.assertNotEqual(self.photo(), avant)
        pose = self.photo()
        r = self.joue("--annule")
        self.assertEqual((r["go"], r["avant"], r["apres"], r["savoirs"]["ajoutes"]), (False, "qa", "dev", ["ecran"]))
        self.assertEqual(self.photo(), pose, "l'aperçu de l'annulation n'écrit rien")
        r = self.joue("--annule", "--go")
        self.assertEqual((r["ok"], r["annulable"], r["fiche"]["modele"]), (True, False, "opus[1m]"))
        self.assertEqual(self.photo(), avant)
        self.refuse("rien_a_annuler", "--annule", "--go")

    def test_rien_a_annuler(self):
        self.refuse("rien_a_annuler", "--annule")

    def test_une_modification_depuis_n_est_pas_ecrasee(self):
        self.passe()
        v = self.reglages()
        v["env"]["NEUF"] = "1"
        self.reglages(v)
        self.assertIn(".claude/settings.json", self.refuse("modifie_depuis", "--annule", "--go")["message"])

    def test_ce_que_l_agent_a_ecrit_ailleurs_ne_gene_pas(self):
        self.passe()
        self.ecris(self.chez("brain", "mind", "todo.md"), "avancé\n")
        self.assertTrue(self.joue("--annule", "--go")["ok"])
        self.assertEqual(self.lis(self.chez("brain", "mind", "todo.md")), "avancé\n")


class Fraicheur(Base):
    def setUp(self):
        super().setUp()
        self.avant = self.photo()
        self.passe()
        self.ecris(os.path.join(self.fiches, "qa.md"), QA + "Une règle neuve.\n")

    def test_la_copie_suit_sa_fiche(self):
        self.assertEqual(self.joue()["copie"], "perimee")
        self.joue("--rafraichir")
        self.assertNotIn("règle neuve", self.lis(self.chez(profil.COPIE)))
        self.assertEqual(self.joue("--rafraichir", "--go")["copie"], "a_jour")
        self.assertIn("règle neuve", self.lis(self.chez(profil.COPIE)))

    def ouvre(self, evenement="SessionStart"):
        subprocess.run(["git", "init", "-q", self.agent], check=True)     # la mémoire se cherche dans un dépôt
        env = dict(os.environ, CLAUDE_PROJECT_DIR=self.agent, PYTHONUTF8="1",
                   HARNAIS_BATTEMENT=os.path.join(self.maison, "battement"))
        env.pop("CLAUDE_PLUGIN_DATA", None)
        r = subprocess.run([sys.executable, os.path.join(PY, "main.py"), "briefing"], cwd=self.agent, env=env,
                           input=json.dumps({"hook_event_name": evenement, "session_id": "s", "cwd": self.agent,
                                             "source": "startup", "prompt": "bonjour"}),
                           capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("non rafraîchie", r.stderr)
        return r.stdout

    def test_l_ouverture_d_une_session_rafraichit_et_le_dit(self):
        self.assertNotIn("fiche de profil a changé", self.ouvre("UserPromptSubmit"))
        self.assertNotIn("règle neuve", self.lis(self.chez(profil.COPIE)))
        self.assertIn("fiche de profil a changé", self.ouvre())
        self.assertIn("règle neuve", self.lis(self.chez(profil.COPIE)))
        self.assertNotIn("fiche de profil a changé", self.ouvre())

    def test_l_ouverture_n_ecrase_pas_une_correction_a_la_main(self):
        f = self.chez(profil.COPIE)
        self.ecris(f, self.lis(f) + "ma correction\n")
        self.assertIn("corrigé à la main", self.ouvre())
        self.assertIn("ma correction", self.lis(f))

    def test_rafraichir_n_empeche_pas_d_annuler(self):
        self.joue("--rafraichir", "--go")
        self.assertTrue(self.joue("--annule", "--go")["ok"])
        self.assertEqual(self.photo(), self.avant)

    def test_une_fiche_disparue_laisse_la_copie(self):
        os.unlink(os.path.join(self.fiches, "qa.md"))
        r = self.joue("--rafraichir", "--go")
        self.assertEqual((r["copie"], r["avant"]), ("sans_source", "qa"))
        self.assertIn("# Profil QA", self.lis(self.chez(profil.COPIE)))


if __name__ == "__main__":
    unittest.main()
