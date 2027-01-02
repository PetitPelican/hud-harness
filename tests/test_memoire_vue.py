# -*- coding: utf-8 -*-
"""Essais de `harnais memoire` — vue unifiée Faits · Esprit · Leçons."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RACINE, "py"))

import memoire_vue
import socle


def _git(d, *args):
    subprocess.run(["git"] + list(args), cwd=d, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class MemoireVueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="test-mem-vue-")
        self.mem_root = os.path.join(self.tmp, "mem-root")
        os.makedirs(self.mem_root)
        self._old_mem = os.environ.get("CLAUDE_MEMOIRE_RACINE")
        self._old_home = os.environ.get("HOME")
        os.environ["CLAUDE_MEMOIRE_RACINE"] = self.mem_root
        os.environ["HOME"] = self.tmp

    def tearDown(self):
        if self._old_mem is None:
            os.environ.pop("CLAUDE_MEMOIRE_RACINE", None)
        else:
            os.environ["CLAUDE_MEMOIRE_RACINE"] = self._old_mem
        if self._old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = self._old_home
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _cree_lecons(self, projet_dir):
        slug = socle.cle_memoire(os.path.realpath(projet_dir))
        mem = os.path.join(self.mem_root, slug, "memory")
        os.makedirs(os.path.join(mem, "archive"), exist_ok=True)
        with open(os.path.join(mem, "MEMORY.md"), "w", encoding="utf-8") as f:
            f.write("# Index\n")
        with open(os.path.join(mem, "note-active.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: Note active\ndescription: Règle vérifiée\n---\n\n> **mesuré** · 01/01/2027\n\nContenu.\n")
        with open(os.path.join(mem, "note-epinglee.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: Note épinglée\ndescription: Toujours vraie\n---\n\n> **dit** · 01/01/2027\n\nContenu.\n")
        with open(os.path.join(mem, "note-croyance.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: Hypothèse\ndescription: À vérifier\n---\n\n> **supposé** · 01/01/2027\n\nContenu.\n")
        with open(os.path.join(mem, "archive", "vieille.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: Vieille note\n---\nAncienne.\n")
        with open(os.path.join(mem, ".usage.json"), "w", encoding="utf-8") as f:
            json.dump({
                "_depuis": "2026-09-01",
                "note-active": {"n": 4, "vu": "2027-01-01", "conf": 82.4, "res": 2},
                "note-epinglee": {"epingle": True, "n": 1, "vu": "2026-01-01"},
                "note-croyance": {"n": 1, "vu": "2026-10-01", "conf": 36.0},
            }, f)
        return mem

    def test_projet_seul_brain(self):
        proj = os.path.join(self.tmp, "solo")
        os.makedirs(os.path.join(proj, "brain", "fact"))
        os.makedirs(os.path.join(proj, "brain", "mind"))
        _git(proj, "init", "-q")
        with open(os.path.join(proj, "brain", "fact", "base.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2027-01-01\n---\n# Base du projet\n\n## Cap\nAvancer.\n")
        with open(os.path.join(proj, "brain", "mind", "state.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2027-01-01\ncap: Livrer\nsante: vert\n---\nTout va bien.\n")
        with open(os.path.join(proj, "brain", "mind", "todo.md"), "w", encoding="utf-8") as f:
            f.write("## Parcours — Vue mémoire\n- [>] 1. Étape une\n- [ ] 2. Étape deux\n- [x] 0. Fait\n")
        self._cree_lecons(proj)

        d = memoire_vue.donnees(proj)
        self.assertEqual(d["forme"], "brain")
        self.assertEqual(len(d["faits"]["fiches"]), 1)
        self.assertEqual(d["faits"]["fiches"][0]["titre"], "Base du projet")
        self.assertEqual(d["faits"]["fiches"][0]["sections"], ["Cap"])
        self.assertTrue(d["esprit"]["etat"]["existe"])
        self.assertEqual(d["esprit"]["etat"]["cap"], "Livrer")
        self.assertEqual(d["esprit"]["todo"]["ouvertes"], 2)
        self.assertEqual(d["esprit"]["todo"]["parcours"], "Vue mémoire")
        self.assertEqual(d["lecons"]["comptes"]["total"], 4)
        self.assertEqual(d["lecons"]["comptes"]["actives"], 2)
        self.assertEqual(d["lecons"]["comptes"]["archivees"], 1)
        par_nom = {n["nom"]: n for n in d["lecons"]["notes"]}
        self.assertEqual(par_nom["note-active"]["confiance"], 82.4)
        self.assertEqual(par_nom["note-active"]["niveau"], "mesuré")
        self.assertEqual(par_nom["note-epinglee"]["etat"], "actif")
        self.assertTrue(par_nom["note-epinglee"]["epinglee"])
        self.assertEqual(par_nom["note-croyance"]["nature"], "croyance")
        self.assertEqual(par_nom["vieille"]["etat"], "archive")

    def test_projet_equipe(self):
        proj = os.path.join(self.tmp, "equipe")
        agent = os.path.join(proj, "agents", "Alpha")
        os.makedirs(os.path.join(proj, "fact"))
        os.makedirs(os.path.join(proj, "shared"))
        os.makedirs(agent)
        _git(proj, "init", "-q")
        with open(os.path.join(proj, "fact", "rules.md"), "w", encoding="utf-8") as f:
            f.write("# Règles\n")
        with open(os.path.join(proj, "shared", "2027-01-Alpha.md"), "w", encoding="utf-8") as f:
            f.write("- fait quelque chose\n")
        with open(os.path.join(proj, "shared", "2027-01-Beta.md"), "w", encoding="utf-8") as f:
            f.write("- autre agent\n")
        with open(os.path.join(agent, "state.md"), "w", encoding="utf-8") as f:
            f.write("---\nmaj: 2027-01-01\nsante: vert\n---\nOK\n")
        with open(os.path.join(agent, "todo.md"), "w", encoding="utf-8") as f:
            f.write("- [ ] Une tâche\n")
        self._cree_lecons(proj)

        d = memoire_vue.donnees(agent)
        self.assertEqual(d["forme"], "equipe")
        self.assertEqual(d["agent"], "Alpha")
        self.assertEqual(len(d["faits"]["fiches"]), 1)
        self.assertEqual(d["faits"]["fiches"][0]["nom"], "rules.md")
        self.assertEqual(d["esprit"]["carnet"]["fichiers"][0]["nom"], "2027-01-Alpha.md")
        self.assertEqual(len(d["esprit"]["carnet"]["fichiers"]), 1)
        self.assertEqual(d["lecons"]["comptes"]["total"], 4)

    def test_sans_memoire_et_cli_json(self):
        vide = os.path.join(self.tmp, "vide")
        os.makedirs(vide)
        p = subprocess.run(
            [sys.executable, os.path.join(RACINE, "py", "main.py"), "memoire", vide, "--json"],
            capture_output=True, text=True, check=True,
        )
        d = json.loads(p.stdout)
        self.assertEqual(d["forme"], "hors-depot")
        self.assertEqual(d["faits"]["fiches"], [])
        self.assertFalse(d["esprit"]["etat"]["existe"])

    def test_curateur_auto_endort_archive_et_reveille(self):
        import datetime
        import curateur
        import usage
        proj = os.path.join(self.tmp, "cur")
        os.makedirs(proj)
        _git(proj, "init", "-q")
        mem = self._cree_lecons(proj)
        with open(os.path.join(mem, "MEMORY.md"), "w", encoding="utf-8") as f:
            f.write("# Index\n- [Hypothèse](note-croyance.md)\n- [Active](note-active.md)\n")
        # note-croyance (supposé → pente 0.5) vue le 01/10/2026 : à archiver le 02/01/2027 (> 90*0.5=45j)
        arch, dorm = curateur.applique_auto(mem, auj=datetime.date(2027, 1, 2))
        self.assertGreaterEqual(arch, 1)
        self.assertTrue(os.path.isfile(os.path.join(mem, "archive", "note-croyance.md")))
        self.assertFalse(os.path.isfile(os.path.join(mem, "note-croyance.md")))
        with open(os.path.join(mem, "MEMORY.md"), encoding="utf-8") as f:
            idx = f.read()
        self.assertNotIn("(note-croyance.md)", idx)
        self.assertIn("(note-active.md)", idx)
        # Deuxième appel le même jour : no-op
        self.assertEqual(curateur.applique_auto(mem, auj=datetime.date(2027, 1, 2)), (0, 0))
        # Réveil d'une note dormante à la relecture
        u = curateur.usage(mem)
        u["note-active"]["etat"] = "dormante"
        curateur.ecrire_usage(mem, u)
        usage.note_l_usage(os.path.join(mem, ".usage.json"), "note-active", "s1", "2027-01-02")
        self.assertNotIn("etat", curateur.usage(mem)["note-active"])

    def test_confiance_fiches_faits_et_hotes(self):
        import antigravity
        import faits
        import nature
        import opencode
        import usage
        proj = os.path.join(self.tmp, "conf")
        fact = os.path.join(proj, "brain", "fact")
        os.makedirs(fact)
        _git(proj, "init", "-q")
        fiche = os.path.join(fact, "rules.md")
        with open(fiche, "w", encoding="utf-8") as f:
            f.write("# Règles\n")
        # 1. Lecture via Antigravity (read_file)
        e_agy = antigravity.entree({
            "hookEventName": "PostToolUse",
            "conversationId": "conv-agy-1",
            "cwd": proj,
            "workspacePaths": [proj],
            "toolCall": {"name": "read_file", "args": {"Path": fiche}},
            "toolResult": "ok",
        })
        self.assertEqual(e_agy["tool_response"].get("output"), "ok")
        usage.main(json.dumps(e_agy))
        # 2. Lecture via OpenCode (read)
        e_oc = opencode.entree({
            "moment": "PostToolUse",
            "session": "ses-oc-1",
            "dossier": proj,
            "outil": "read",
            "args": {"path": fiche},
            "resultat": "ok",
        })
        usage.main(json.dumps(e_oc))
        lec = faits.lis_lectures(fact)
        self.assertEqual(lec["fiches"]["rules.md"]["n"], 2)
        # 3. Résultat causal sur la session Antigravity : réussite puis garde
        self.assertEqual(faits.resultat_lectures(fact, "conv-agy-1", nature.REUSSITE), 1)
        # Vidage causal : un second appel sur la même session ne change plus rien
        self.assertEqual(faits.resultat_lectures(fact, "conv-agy-1", nature.GARDE), 0)
        d = memoire_vue.donnees(proj)
        f0 = d["faits"]["fiches"][0]
        self.assertEqual(f0["lectures"], 2)
        self.assertEqual(f0["confiance"], 82.4)
        self.assertEqual(f0["res"], 1)

    def test_respecte_claude_config_dir(self):
        proj = os.path.join(self.tmp, "pro-proj")
        os.makedirs(proj)
        _git(proj, "init", "-q")
        cfg_pro = os.path.join(self.tmp, ".claude-pro")
        slug = socle.cle_memoire(os.path.realpath(proj))
        mem_pro = os.path.join(cfg_pro, "projects", slug, "memory")
        os.makedirs(mem_pro)
        with open(os.path.join(mem_pro, "lecon-pro.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: Leçon Pro\n---\n> **dit** · 01/01/2027\n")
        old_mem = os.environ.pop("CLAUDE_MEMOIRE_RACINE", None)
        old_cfg = os.environ.get("CLAUDE_CONFIG_DIR")
        try:
            os.environ["CLAUDE_CONFIG_DIR"] = cfg_pro
            d = memoire_vue.donnees(proj)
            self.assertEqual(d["lecons"]["dossier"], mem_pro)
            self.assertEqual(d["lecons"]["comptes"]["total"], 1)
            self.assertEqual(d["lecons"]["notes"][0]["nom"], "lecon-pro")
            self.assertEqual(socle.memoire_auto(proj), mem_pro)
        finally:
            if old_mem is not None:
                os.environ["CLAUDE_MEMOIRE_RACINE"] = old_mem
            if old_cfg is None:
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
            else:
                os.environ["CLAUDE_CONFIG_DIR"] = old_cfg

    def test_recherche_trois_temps(self):
        proj = os.path.join(self.tmp, "rech")
        os.makedirs(os.path.join(proj, "brain", "fact"))
        os.makedirs(os.path.join(proj, "brain", "mind"))
        _git(proj, "init", "-q")
        with open(os.path.join(proj, "brain", "fact", "rules.md"), "w", encoding="utf-8") as f:
            f.write("# Règles\n\n## Déploiement\nToujours vérifier le certificat avant mise en ligne.\n")
        self._cree_lecons(proj)

        # Étape 1 : index court
        r1 = memoire_vue.cherche(proj, "certificat")
        self.assertEqual(r1["total"], 1)
        hit = r1["resultats"][0]
        self.assertEqual(hit["id"], "fait:rules")
        self.assertEqual(hit["ligne"], 4)
        self.assertIn("certificat", hit["extrait"])

        # Étape 2 : contexte borné autour de la ligne
        r2 = memoire_vue.contexte(proj, hit["id"], ligne=hit["ligne"], rayon=2)
        self.assertIsNotNone(r2)
        self.assertEqual(r2["sections"][0]["titre"], "Déploiement")
        self.assertIn("certificat", r2["extrait"])

        # Étape 3 : détail complet
        r3 = memoire_vue.detail(proj, hit["id"])
        self.assertIsNotNone(r3)
        self.assertIn("# Règles", r3["contenu"])


if __name__ == "__main__":
    unittest.main()
