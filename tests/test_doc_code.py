# -*- coding: utf-8 -*-
"""LA DOCUMENTATION SOUS GARDE : ce qu'elle fait taper existe, et ce qu'elle décrit est
l'organisation d'aujourd'hui.

Repris le 29/12/2026 du contrôle shell `doc-code`, qui lançait des centaines de
processus pour lire des fichiers. Mêmes questions, mêmes contre-exemples : une
fiche fabriquée porte chaque défaut et doit mordre, une fiche saine ne mord jamais.
"""
import glob
import os
import re
import sys
import unittest

DEPOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(DEPOT, "py"))
import main  # noqa: E402

NATIVES = set("loop compact clear resume plugin config help model memory agents hooks "
              "permissions status init".split())
NOMBRES = ("zero un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze "
           "seize dix-sept dix-huit dix-neuf vingt vingt-et-une vingt-deux vingt-trois vingt-quatre "
           "vingt-cinq").split()
COMPETENCE = re.compile(r"`/([a-z][a-z0-9-]*)[` ]")
CHEMIN = re.compile(r"(?:^|[` (])((?:\.claude/skills|skills|controles|hooks|bin|py|rappels|\.claude-plugin)"
                    r"/[A-Za-z0-9._/<>*-]+)", re.M)
GARDES_DITES = re.compile(r"\b([0-9]+|%s) gardes\b" % "|".join(sorted(NOMBRES[2:], key=len, reverse=True)), re.I)


def lis(f):
    with open(f, encoding="utf-8") as h:
        return h.read()


def nom(f):
    return os.path.relpath(f, DEPOT).replace(os.sep, "/")


def fiches():
    motifs = ("README.md", "COMMENT-CA-MARCHE.md", "controles/LISEZMOI.md", "skills/*/SKILL.md",
              "skills/*/templates/*.md", "skills/*/references/*.md")
    return [f for m in motifs for f in sorted(glob.glob(os.path.join(DEPOT, m)))]


def modules():
    return sorted(glob.glob(os.path.join(DEPOT, "py", "*.py")))


def annoncees():
    """Les sous-commandes que l'aide du programme ouvre sur un nom."""
    return set(re.findall(r"^  ([a-z][a-z-]*) ", main.AIDE, re.M)) | {"version"}


def citees(texte):
    """`harnais x` partout ; sans accent grave, seulement en tête de ligne d'un bloc de
    code — en prose, « harnais qui… » est un mot."""
    out, bloc = [], False
    for l in texte.split("\n"):
        if re.match(r"[ \t]*```", l):
            bloc = not bloc
            continue
        out += re.findall(r"`harnais ([a-z][a-z-]*)", l)
        m = re.match(r"[ \t]*harnais ([a-z][a-z-]*)", l) if bloc else None
        if m:
            out.append(m.group(1))
    return out


def inconnues(texte):
    return sorted(set(citees(texte)) - annoncees())


def competences_mortes(texte):
    return sorted(s for s in set(COMPETENCE.findall(texte)) - NATIVES
                  if not os.path.isfile(os.path.join(DEPOT, "skills", s, "SKILL.md")))


def chemins_morts(texte):
    """`.claude/skills/x` se lit `skills/x` ; un gabarit (`<plateforme>`, `*`) n'est pas un chemin."""
    return sorted(p for p in set(CHEMIN.findall(texte)) if not re.search(r"[<>*]", p)
                  and not os.path.exists(os.path.join(DEPOT, re.sub(r"^\.claude/", "", p).rstrip("/"))))


def avant_actuelle(texte):
    """Compté en lignes : un paragraphe de migration peut citer l'ancienne, pas s'y installer."""
    lignes = texte.split("\n")
    a = sum(1 for l in lignes if re.search(r"\.(fact|mind)/", l))
    return a > sum(1 for l in lignes if "brain/" in l)


def gardes():
    """Les NUMÉROS de garde du code : une garde peut porter deux noms (B4-demande, B4-cible)."""
    code = "".join(lis(os.path.join(DEPOT, "py", m)) for m in ("attente.py", "experts.py"))
    return sorted(set(map(int, re.findall(r'"B([0-9]+)-', code))))


def gardes_mal_comptees(texte):
    n = len(gardes())
    return [d for d in GARDES_DITES.findall(texte)
            if (NOMBRES.index(d.lower()) if d.lower() in NOMBRES else int(d)) != n]


def gardes_absentes(texte):
    return [g for g in gardes() if not re.search(r"^\| \*\*B%d\*\* \|" % g, texte, re.M)]


class Documentation(unittest.TestCase):

    def releve(self, fichiers, question):
        return {nom(f): r for f in fichiers for r in [question(lis(f))] if r}

    def test_chaque_commande_citee_existe(self):
        self.assertTrue({"adopte", "curateur"} <= annoncees(), "l'aide ne se lit plus : essai aveugle")
        self.assertGreater(sum(len(citees(lis(f))) for f in fiches() + modules()), 20, "relevé aveugle")
        self.assertEqual(self.releve(fiches() + modules(), inconnues), {})

    def test_chaque_competence_citee_existe_dans_les_fiches_et_dans_les_messages(self):
        self.assertGreater(sum(len(COMPETENCE.findall(lis(f))) for f in fiches()), 10, "relevé aveugle")
        self.assertEqual(self.releve(fiches() + modules(), competences_mortes), {})

    def test_chaque_chemin_du_depot_cite_existe(self):
        self.assertGreater(sum(len(CHEMIN.findall(lis(f))) for f in fiches()), 5, "relevé aveugle")
        self.assertEqual(self.releve(fiches(), chemins_morts), {})

    def test_aucune_fiche_ne_decrit_l_organisation_d_avant(self):
        self.assertEqual(self.releve(fiches(), avant_actuelle), {})
        self.assertEqual([nom(f) for f in fiches() if f.endswith("SKILL.md")
                          and re.search(r"ORGANISATION D.AVANT", lis(f))], [])
        for f in ("README.md", "COMMENT-CA-MARCHE.md", "skills/agentic-init/templates/foundation-CLAUDE.md",
                  "skills/agentic-init/templates/cto-CLAUDE.md"):
            self.assertIn("brain/", lis(os.path.join(DEPOT, f)), f)

    def test_le_mode_d_emploi_annonce_le_nombre_de_controles_du_lanceur(self):
        dit = re.search(r"^([0-9]+) contrôles, lancés d.un seul geste", lis(os.path.join(DEPOT, "controles", "LISEZMOI.md")), re.M)
        reel = re.findall(r'\("[^"]+", +"[^"]+\.(?:py|sh)"\)', lis(os.path.join(DEPOT, "controles", "tous-les-controles.py")))
        self.assertTrue(reel, "relevé aveugle")
        self.assertEqual(int(dit.group(1)), len(reel))

    def test_les_gardes_de_fin_de_tour_sont_comptees_et_nommees(self):
        self.assertGreaterEqual(len(gardes()), 10, "relevé aveugle")
        self.assertEqual(self.releve(fiches(), gardes_mal_comptees), {})
        self.assertEqual(gardes_absentes(lis(os.path.join(DEPOT, "COMMENT-CA-MARCHE.md"))), [])


class ContreExemples(unittest.TestCase):

    def test_les_declencheurs_annonces_sont_ceux_de_la_table(self):
        import json
        with open(os.path.join(DEPOT, "hooks", "hooks.json"), encoding="utf-8") as h:
            poses = sum(len(g["hooks"]) for gs in json.load(h)["hooks"].values() for g in gs)
        with open(os.path.join(DEPOT, "README.md"), encoding="utf-8") as h:
            self.assertIn("les %s déclencheurs" % NOMBRES[poses], h.read())

    def test_une_fiche_fausse_mord_partout(self):
        self.assertEqual(inconnues("lancer `harnais inexistant` puis :\n```\nharnais fantome --x\n```\n"
                                   "harnais qui passe\n"), ["fantome", "inexistant"])
        fausse = ("lancer `/agentic-upgrade` puis `/agentic-sync --x`, puis `/agentic-adopte`\n"
                  "python3 skills/agentic-team/scripts/agentic-team.py, ou `bin/harnais-<plateforme>`\n"
                  "la mémoire est dans `.mind/`\net les faits dans `.fact/`\n")
        self.assertEqual(competences_mortes(fausse), ["agentic-sync", "agentic-upgrade"])
        self.assertEqual(chemins_morts(fausse), ["skills/agentic-team/scripts/agentic-team.py"])
        self.assertTrue(avant_actuelle(fausse))

    def test_un_faux_compte_de_gardes_mord_en_lettres_et_en_chiffres(self):
        n = len(gardes())
        self.assertEqual(gardes_mal_comptees("les %s gardes, puis %d gardes, puis Les %s gardes"
                                             % (NOMBRES[n - 1], n + 1, NOMBRES[n])), [NOMBRES[n - 1], str(n + 1)])
        self.assertEqual(gardes_absentes("| **B1** | x |\n"), [g for g in gardes() if g != 1])

    def test_une_fiche_saine_ne_mord_nulle_part(self):
        saine = ("lancer `/agentic-adopte`, lire `skills/agentic-adopte/SKILL.md`, `harnais adopte`\n"
                 "la mémoire est dans `brain/mind/`, jadis `.mind/`\nles %d gardes\n" % len(gardes())
                 + "".join("| **B%d** | x |\n" % g for g in gardes()))
        for question in (inconnues, competences_mortes, chemins_morts, avant_actuelle, gardes_mal_comptees,
                         gardes_absentes):
            self.assertFalse(question(saine), question.__name__)


if __name__ == "__main__":
    unittest.main()
