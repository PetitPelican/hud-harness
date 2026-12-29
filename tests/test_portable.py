# -*- coding: utf-8 -*-
"""LE PAQUET PASSE PARTOUT : rien de ce qu'il livre ne vise un poste, un système ou un
dépôt que son lecteur n'a pas.

Demandé par le commanditaire le 29/12/2026. Remplace le contrôle `sans-rappels`, dont
le témoin était un programme pour un seul système, absent du dépôt public.
"""
import glob
import os
import re
import unittest

DEPOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
INTERDITS = {
    "une application d'un seul système": r"osascript|\bReminders\b|\bRappels\b|launchctl|rappels-darwin",
    "un terminal qu'on ne peut pas supposer": r"\bc?tmux\b",
    "un dossier personnel": r"/Users/[a-z]|/home/[a-z]|[A-Z]:\\\\?Users\\\\?[A-Za-z]",
    "un dépôt privé": r"claude-starter",
}
# Fichier → motif toléré. Une ligne ici est une dette : elle dit pourquoi.
TOLERES = {}


def livres():
    motifs = ("*.md", "bin/*", "hooks/*", "py/*.py", "skills/**/*")
    return sorted({f for m in motifs for f in glob.glob(os.path.join(DEPOT, m), recursive=True)
                   if os.path.isfile(f) and "__pycache__" not in f})


def trouves(texte):
    return sorted(quoi for quoi, motif in INTERDITS.items() if re.search(motif, texte))


class Portable(unittest.TestCase):

    def test_rien_de_livre_ne_vise_un_poste_ou_un_systeme(self):
        fautes, vus = {}, set()
        for f in livres():
            nom = os.path.relpath(f, DEPOT).replace(os.sep, "/")
            with open(f, encoding="utf-8") as h:
                t = trouves(h.read())
            if TOLERES.get(nom) in t:
                vus.add(nom)
                t.remove(TOLERES[nom])
            if t:
                fautes[nom] = t
        self.assertEqual(fautes, {})
        self.assertEqual(vus, set(TOLERES), "une tolérance qui ne sert plus se retire")

    def test_le_releve_lit_bien_le_paquet(self):
        noms = {os.path.relpath(f, DEPOT).replace(os.sep, "/") for f in livres()}
        self.assertTrue({"bin/harnais", "py/attente.py", "README.md", "hooks/hooks.json",
                         "skills/agentic-adopte/SKILL.md"} <= noms)

    def test_temoins(self):
        for texte in ("subprocess.run(['osascript'])", "dans tmux", "cd /Users/untel/x", "cp ~/A/claude-starter/x",
                      "C:\\Users\\Untel\\x"):
            self.assertEqual(len(trouves(texte)), 1, texte)
        self.assertEqual(trouves("macOS : brew install python · Windows : winget · C:\\Users\\<votre nom>"), [])


if __name__ == "__main__":
    unittest.main()
