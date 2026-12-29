# -*- coding: utf-8 -*-
"""Le dépôt du paquet change de nom (22/12/2026) : claude-harness → hud-harness.
Un projet neuf déclare la nouvelle adresse ; un projet qui déclare encore l'ancienne
est déplacé ; une adresse que l'humain a choisie lui-même n'est pas touchée."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ICI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ICI, "..", "py"))

import adopte
import bascule
import equipe
import niveau

NEUF = "PetitPelican/hud-harness"
ANCIEN = "PetitPelican/claude-harness"


def reglage(repo, autre=None):
    d = {"permissions": {"deny": ["Read(**/.env*)"]},
         "extraKnownMarketplaces": {"atelier": {"source": {"source": "github", "repo": repo}}},
         "enabledPlugins": {"harnais@atelier": True}}
    if autre:
        d["extraKnownMarketplaces"]["autre"] = autre
    return d


def repo_de(d):
    return d["extraKnownMarketplaces"]["atelier"]["source"]["repo"]


class Adresse(unittest.TestCase):

    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="harnais-depot-")
        self.addCleanup(shutil.rmtree, self.d, True)
        self.f = os.path.join(self.d, "settings.json")

    def ecris(self, d):
        with open(self.f, "w", encoding="utf-8") as h:
            json.dump(d, h)

    def test_une_seule_adresse_dans_le_paquet(self):
        self.assertEqual(adopte.DEPOT, NEUF)
        self.assertEqual(equipe.DEPOT, NEUF)
        self.assertEqual(bascule.DEPOT, NEUF)

    def test_un_projet_neuf_declare_la_nouvelle(self):
        texte, manque = adopte.reglages(self.f)
        self.assertTrue(manque)
        self.assertEqual(repo_de(json.loads(texte)), NEUF)

    def test_l_ancienne_adresse_est_deplacee(self):
        self.ecris(reglage(ANCIEN, autre={"source": {"source": "github", "repo": "x/y"}}))
        texte, manque = adopte.reglages(self.f)
        v = json.loads(texte)
        self.assertEqual(repo_de(v), NEUF)
        self.assertEqual(len(manque), 1)
        # Le reste ne bouge pas : permissions, autre marché, paquet activé.
        self.assertEqual(v["permissions"], {"deny": ["Read(**/.env*)"]})
        self.assertEqual(v["extraKnownMarketplaces"]["autre"]["source"]["repo"], "x/y")
        self.assertIs(v["enabledPlugins"]["harnais@atelier"], True)

    def test_la_nouvelle_adresse_ne_reecrit_rien(self):
        self.ecris(reglage(NEUF))
        _, manque = adopte.reglages(self.f)
        self.assertEqual(manque, [])

    def test_une_adresse_choisie_par_l_humain_reste(self):
        # TÉMOIN : un miroir ou une copie de travail déclarée à la main n'est pas « l'ancienne ».
        self.ecris(reglage("quelquun/mon-miroir"))
        texte, manque = adopte.reglages(self.f)
        self.assertEqual(manque, [])
        self.assertEqual(repo_de(json.loads(texte)), "quelquun/mon-miroir")

    def test_niveau_deplace_aussi(self):
        """De bout en bout : un projet `brain/` qui déclare l'ancienne adresse reçoit la nouvelle."""
        subprocess.run(["git", "init", "-q", self.d], check=True)
        for p in ("brain/fact/base.md", "brain/mind/state.md", "brain/mind/todo.md"):
            os.makedirs(os.path.dirname(os.path.join(self.d, p)), exist_ok=True)
            with open(os.path.join(self.d, p), "w", encoding="utf-8") as h:
                h.write("cap: x\n")
        os.makedirs(os.path.join(self.d, ".claude"))
        self.f = os.path.join(self.d, ".claude", "settings.json")
        self.ecris(reglage(ANCIEN))
        plan, refus = niveau.planifie(self.d)
        self.assertIsNone(refus)
        self.assertEqual(len(plan.reglages), 1)
        self.assertEqual(niveau.applique(plan), [])
        with open(self.f, encoding="utf-8") as h:
            self.assertEqual(repo_de(json.load(h)), NEUF)
        self.assertEqual(niveau.planifie(self.d)[0].reglages, [])

    def test_bascule_deplace_aussi(self):
        d = reglage(ANCIEN)
        bascule.declare(d)
        self.assertEqual(repo_de(d), NEUF)
        d = reglage("quelquun/mon-miroir")
        bascule.declare(d)
        self.assertEqual(repo_de(d), "quelquun/mon-miroir")


if __name__ == "__main__":
    unittest.main()
