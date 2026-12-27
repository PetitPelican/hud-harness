# -*- coding: utf-8 -*-
"""`harnais sauvegarde inventaire` (22/12/2026) : ce que la sauvegarde de l'atelier
emporterait, à blanc. Rien n'est écrit, rien n'est envoyé."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(ICI, "..", "py")
sys.path.insert(0, PY)

import sauvegarde


def ecris(base, rel, texte):
    p = os.path.join(base, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as h:
        h.write(texte)
    return p


def photo(*racines):
    """Chaque fichier sous les racines, avec sa date : de quoi prouver qu'on n'a rien écrit."""
    vu = {}
    for r in racines:
        for d, _, fs in os.walk(r):
            for f in fs:
                p = os.path.join(d, f)
                vu[p] = os.stat(p).st_mtime_ns
    return vu


class Inventaire(unittest.TestCase):

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp(prefix="essai-sauvegarde-"))
        self.racine = os.path.join(self.d, "atelier")
        self.maison = os.path.join(self.d, "maison")
        # Un agent seul.
        self.alpha = os.path.join(self.racine, "Alpha")
        subprocess.run(["git", "init", "-q", "-b", "main", self.alpha], check=True)
        ecris(self.alpha, ".claude/settings.json", '{"enabledPlugins":{"harnais@atelier":true}}')
        ecris(self.alpha, ".claude/settings.local.json", "{}")
        ecris(self.alpha, ".claude/skills/parcours/SKILL.md", "un savoir-faire\n")
        ecris(self.alpha, "CLAUDE.md", "# Alpha\n")
        ecris(self.alpha, "brain/fact/base.md", "---\ncap: x\n---\n")
        ecris(self.alpha, "brain/mind/todo.md", "# todo\n")
        ecris(self.alpha, "docs/decisions.md", "# Décisions\n")
        ecris(self.alpha, "docs/autre.md", "pas de la mémoire\n")
        ecris(self.alpha, "src/app.py", "print('le code a son propre dépôt')\n")
        ecris(self.alpha, "brain/node_modules/x/index.js", "cache\n")
        # Une équipe « un dossier par agent ».
        self.equipe = os.path.join(self.racine, "Beta")
        subprocess.run(["git", "init", "-q", "-b", "main", self.equipe], check=True)
        ecris(self.equipe, "CLAUDE.md", "# Beta\n")
        ecris(self.equipe, "fact/base.md", "---\ncap: y\n---\n")
        for a in ("PO", "QA"):
            ecris(self.equipe, "agents/%s/.claude/settings.json" % a, '{"enabledPlugins":{"harnais@atelier":true}}')
            ecris(self.equipe, "agents/%s/CLAUDE.md" % a, "# %s\n" % a)
            ecris(self.equipe, "agents/%s/mind/state.md" % a, "---\nmaj: 2026-12-22\n---\n")
        # Un dossier sans paquet ni mémoire : pas un agent.
        ecris(self.racine, "rangement/notes.txt", "x\n")
        # Le compte.
        ecris(self.maison, ".claude/CLAUDE.md", "# consignes du compte\n")
        ecris(self.maison, ".claude/settings.json", "{}")
        ecris(self.maison, ".claude/projects/C--Alpha/memory/MEMORY.md", "- un fait\n")
        ecris(self.maison, ".claude/projects/C--Alpha/1234.jsonl", '{"conversation": "jamais"}\n')
        ecris(self.maison, ".claude/plugins/installed_plugins.json",
              json.dumps({"plugins": {"harnais@atelier": [{"scope": "user", "version": "1.0.0"}]}}))
        self.env = mock.patch.dict(os.environ, {
            "CLAUDE_PLUGIN_DATA": os.path.join(self.d, "data"),
            "HOME": self.maison, "USERPROFILE": self.maison})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def releve(self):
        return sauvegarde.inventaire(self.racine, self.maison)

    def unite(self, inv, nom):
        return next(u for u in inv["unites"] if u["nom"] == nom)

    def chemins(self, u):
        return sorted(f["chemin"] for f in u["fichiers"])

    def test_un_agent_seul_emporte_sa_forme_et_sa_memoire_rien_d_autre(self):
        inv = self.releve()
        self.assertEqual(inv["format"], 1)
        a = self.unite(inv, "Alpha")
        self.assertEqual(a["sorte"], "agent")
        self.assertEqual(self.chemins(a), [".claude/settings.json", ".claude/skills/parcours/SKILL.md",
                                           "CLAUDE.md", "brain/fact/base.md", "brain/mind/todo.md",
                                           "docs/decisions.md"])
        self.assertEqual(a["octets"], sum(f["octets"] for f in a["fichiers"]))
        self.assertIn({"chemin": ".claude/settings.local.json", "raison": "réglages locaux : restent sur le poste"},
                      a["exclus"])
        self.assertNotIn("rangement", [u["nom"] for u in inv["unites"]])

    def test_une_equipe_a_sa_racine_et_un_agent_par_dossier(self):
        inv = self.releve()
        racine = self.unite(inv, "Beta")
        self.assertEqual(racine["sorte"], "equipe")
        self.assertEqual(self.chemins(racine), ["CLAUDE.md", "fact/base.md"],
                         "la racine d'équipe n'emporte pas les dossiers de ses agents")
        po = self.unite(inv, "Beta · PO")
        self.assertEqual(po["sorte"], "agent")
        self.assertEqual(self.chemins(po), [".claude/settings.json", "CLAUDE.md", "mind/state.md"])

    def test_le_compte_emporte_consignes_reglages_et_memoires_jamais_les_transcriptions(self):
        inv = self.releve()
        c = self.unite(inv, "Compte")
        self.assertEqual(c["sorte"], "compte")
        self.assertEqual(self.chemins(c), [".claude/CLAUDE.md", ".claude/projects/C--Alpha/memory/MEMORY.md",
                                           ".claude/settings.json"])
        self.assertEqual(c["paquets"], [{"nom": "harnais@atelier", "version": "1.0.0", "portee": "user"}])
        self.assertTrue(any("transcriptions" in j for j in inv["jamais"]))

    def test_un_fichier_de_secrets_ou_une_cle_en_clair_sort_avec_sa_raison_jamais_sa_valeur(self):
        # Aucune valeur en forme de clé n'est fabriquée : la garde du coffre est jouée par ses
        # propres essais ; ici on prouve le branchement (un « oui » du coffre retire le fichier).
        ecris(self.alpha, "brain/mind/a-cacher.md", "contenu neutre\n")
        ecris(self.alpha, "brain/mind/porte-une-cle.md", "MARQUE-ESSAI\n")
        import coffre
        secret = lambda p: p.replace("\\", "/").endswith("a-cacher.md")
        cles = lambda t: [("sorte-essai", 40, "abcd1234")] if "MARQUE-ESSAI" in t else []
        with mock.patch.object(coffre, "fichier_secret", side_effect=secret), \
                mock.patch.object(coffre, "cles", side_effect=cles):
            inv = self.releve()
        a = self.unite(inv, "Alpha")
        self.assertNotIn("brain/mind/a-cacher.md", self.chemins(a))
        self.assertNotIn("brain/mind/porte-une-cle.md", self.chemins(a))
        self.assertIn({"chemin": "brain/mind/a-cacher.md", "raison": "fichier de secrets"}, a["exclus"])
        self.assertIn({"chemin": "brain/mind/porte-une-cle.md",
                       "raison": "clé en clair : sorte-essai (empreinte abcd1234)"}, a["exclus"])
        self.assertNotIn("MARQUE-ESSAI", json.dumps(inv, ensure_ascii=False))

    def test_trop_gros_ou_binaire_reste_sur_le_poste(self):
        ecris(self.alpha, "brain/mind/journal.md", "a" * (sauvegarde.MAX_OCTETS + 1))
        with open(os.path.join(self.alpha, "brain", "fact", "image.png"), "wb") as h:
            h.write(b"\x89PNG\r\n\x1a\n\x00\xff\xfe")
        a = self.unite(self.releve(), "Alpha")
        raisons = {e["chemin"]: e["raison"] for e in a["exclus"]}
        self.assertTrue(raisons["brain/mind/journal.md"].startswith("trop gros"))
        self.assertEqual(raisons["brain/fact/image.png"], "binaire : pas une mémoire lisible")

    def test_un_dossier_qui_mene_ailleurs_est_dit_une_fois_sans_y_descendre(self):
        dehors = os.path.join(self.d, "dehors")
        ecris(dehors, "SKILL.md", "ailleurs\n")
        ecris(dehors, "ref/guide.md", "ailleurs\n")
        lien = os.path.join(self.alpha, ".claude", "skills", "lie")
        try:
            os.symlink(dehors, lien, target_is_directory=True)
        except (OSError, NotImplementedError):
            if os.name != "nt" or subprocess.run(["cmd", "/c", "mklink", "/J", lien, dehors],
                                                 capture_output=True).returncode != 0:
                self.skipTest("ni lien ni jonction possibles ici")
        a = self.unite(self.releve(), "Alpha")
        self.assertFalse(any(c.startswith(".claude/skills/lie") for c in self.chemins(a)))
        liens = [e for e in a["exclus"] if e["chemin"].startswith(".claude/skills/lie")]
        self.assertEqual(len(liens), 1, liens)
        self.assertTrue(liens[0]["raison"].startswith("lien vers un autre dossier"))

    def test_les_savoir_faire_synchronises_par_l_app_ne_sont_pas_sauvegardes(self):
        ecris(self.maison, ".claude/skills/synced/abc/matin/SKILL.md", "de l'app\n")
        ecris(self.maison, ".claude/skills/a-moi/SKILL.md", "le mien\n")
        c = self.unite(self.releve(), "Compte")
        self.assertIn(".claude/skills/a-moi/SKILL.md", self.chemins(c))
        self.assertFalse(any("synced" in x for x in self.chemins(c)))
        self.assertEqual([e["chemin"] for e in c["exclus"] if "synced" in e["chemin"]], [".claude/skills/synced"])

    def test_rien_n_est_ecrit(self):
        avant = photo(self.racine, self.maison)
        self.releve()
        self.assertEqual(photo(self.racine, self.maison), avant)

    def test_la_commande_rend_le_json_et_refuse_un_verbe_inconnu(self):
        sortie = io.StringIO()
        with mock.patch.object(sys, "stdout", sortie):
            code = sauvegarde.main(["inventaire", "--racine", self.racine, "--json"])
        self.assertEqual(code, 0)
        inv = json.loads(sortie.getvalue())
        self.assertEqual(inv["format"], 1)
        self.assertIn("Alpha", [u["nom"] for u in inv["unites"]])
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(sauvegarde.main(["envoie"]), 2)


if __name__ == "__main__":
    unittest.main()
