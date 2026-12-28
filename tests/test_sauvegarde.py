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


class Base(unittest.TestCase):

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
        # La mémoire automatique d'Alpha, là où Claude Code la range.
        ecris(sauvegarde.memoire_auto(self.maison, self.alpha), "MEMORY.md", "- une leçon d'Alpha\n")

    def tearDown(self):
        self.env.stop()
        shutil.rmtree(self.d, ignore_errors=True)

    def releve(self):
        return sauvegarde.inventaire(self.racine, self.maison)

    def unite(self, inv, nom):
        return next(u for u in inv["unites"] if u["nom"] == nom)

    def chemins(self, u):
        return sorted(f["chemin"] for f in u["fichiers"])

class Inventaire(Base):

    def test_un_agent_seul_emporte_sa_forme_et_sa_memoire_rien_d_autre(self):
        inv = self.releve()
        self.assertEqual(inv["format"], 1)
        a = self.unite(inv, "Alpha")
        self.assertEqual(a["sorte"], "agent")
        self.assertEqual(self.chemins(a), [".claude/settings.json", ".claude/skills/parcours/SKILL.md",
                                           "CLAUDE.md", "brain/fact/base.md", "brain/mind/todo.md",
                                           "docs/decisions.md", "memoire-auto/MEMORY.md"])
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
        self.assertEqual(self.chemins(c), [".claude/CLAUDE.md", ".claude/settings.json"])
        self.assertIn({"chemin": ".claude/projects/C--Alpha/memory", "raison": sauvegarde.AUTO_ORPHELINE},
                      c["exclus"], "une mémoire sans agent ne part pas avec le compte")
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


class Lot1Complements(Base):

    def test_chaque_unite_a_sa_cle_et_le_compte_emporte_ses_rechutes(self):
        ecris(self.maison, ".claude/rechutes.md", "- une rechute\n")
        inv = self.releve()
        self.assertEqual(self.unite(inv, "Alpha")["cle"], "Alpha")
        self.assertEqual(self.unite(inv, "Beta")["cle"], "Beta")
        self.assertEqual(self.unite(inv, "Beta · PO")["cle"], "Beta/agents/PO")
        c = self.unite(inv, "Compte")
        self.assertEqual(c["cle"], "compte")
        self.assertIn(".claude/rechutes.md", self.chemins(c))

    def test_une_mention_interdite_par_le_poste_garde_le_fichier_sans_redire_la_mention(self):
        ecris(self.maison, ".claude/harnais-sauvegarde-mentions", "# une par ligne\nMENTION-ESSAI\n")
        ecris(self.alpha, "brain/fact/marque.md", "Ce document est mention-essai.\n")
        ecris(self.alpha, "brain/fact/voisin.md", "MENTION-ESSAIS n'est pas la mention\n")
        inv = self.releve()
        a = self.unite(inv, "Alpha")
        self.assertNotIn("brain/fact/marque.md", self.chemins(a))
        self.assertIn("brain/fact/voisin.md", self.chemins(a), "un mot voisin ne compte pas")
        self.assertIn({"chemin": "brain/fact/marque.md", "raison": sauvegarde.MENTION}, a["exclus"])
        self.assertNotIn("MENTION-ESSAI", json.dumps(inv, ensure_ascii=False).upper().replace("MENTION-ESSAIS", ""))


def contenu(depot):
    """Chaque fichier du dépôt de sauvegarde (hors .git) : chemin relatif → texte."""
    vu = {}
    for d, ds, fs in os.walk(depot):
        ds[:] = [x for x in ds if x != ".git"]
        for f in fs:
            p = os.path.join(d, f)
            with open(p, encoding="utf-8") as h:
                vu[os.path.relpath(p, depot).replace("\\", "/")] = h.read()
    return vu


def commits(depot):
    r = subprocess.run(["git", "-C", depot, "rev-list", "--count", "HEAD"], capture_output=True, text=True)
    return int(r.stdout.strip() or 0)


class Preparer(Base):

    def setUp(self):
        super().setUp()
        self.depot = os.path.join(self.d, "sauvegarde")

    def prepare(self, *cles, go=True):
        return sauvegarde.preparer(self.racine, self.depot, list(cles), self.maison, go=go)

    def test_a_blanc_rien_n_est_ecrit_ni_cree(self):
        avant = photo(self.racine, self.maison)
        r = self.prepare("Alpha", "compte", go=False)
        self.assertFalse(os.path.exists(self.depot), "TÉMOIN : à blanc, pas de dépôt créé")
        self.assertEqual(photo(self.racine, self.maison), avant)
        self.assertIn("CLAUDE.md", r["unites"][0]["retenus"])

    def test_sans_agent_choisi_rien_n_est_lu_ni_ecrit(self):
        r = self.prepare()
        self.assertTrue(r["rien_coche"])
        self.assertEqual(r["unites"], [])
        self.assertFalse(os.path.exists(self.depot))

    def test_recopie_les_choisis_et_eux_seuls_puis_un_commit(self):
        r = self.prepare("Alpha", "compte")
        self.assertTrue(r["commit"])
        vu = contenu(self.depot)
        self.assertEqual(vu["atelier/Alpha/CLAUDE.md"], "# Alpha\n")
        self.assertIn("atelier/Alpha/brain/mind/todo.md", vu)
        self.assertEqual(vu["atelier/Alpha/memoire-auto/MEMORY.md"], "- une leçon d'Alpha\n")
        self.assertIn("compte/.claude/CLAUDE.md", vu)
        self.assertFalse(any("C--Alpha" in k for k in vu), "TÉMOIN : la mémoire orpheline reste")
        self.assertFalse(any(k.startswith("atelier/Beta") for k in vu), "TÉMOIN : Beta n'est pas choisi")
        self.assertFalse(any("settings.local" in k or k.endswith(".jsonl") or "src/" in k for k in vu))
        m = json.loads(vu["sauvegarde.json"])
        self.assertEqual(sorted(m["unites"]), ["Alpha", "compte"])
        self.assertEqual(m["paquets"], [{"nom": "harnais@atelier", "version": "1.0.0", "portee": "user"}])
        self.assertEqual(commits(self.depot), 1)

    def test_rien_de_neuf_pas_de_commit(self):
        self.prepare("Alpha")
        r = self.prepare("Alpha")
        self.assertTrue(r["rien_de_neuf"])
        self.assertIsNone(r["commit"])
        self.assertEqual(commits(self.depot), 1)

    def test_un_fichier_disparu_se_retire_sans_toucher_l_unite_voisine(self):
        self.prepare("Beta", "Beta/agents/PO", "Beta/agents/QA")
        os.remove(os.path.join(self.equipe, "agents", "PO", "mind", "state.md"))
        r = self.prepare("Beta", "Beta/agents/PO")
        po = next(u for u in r["unites"] if u["cle"] == "Beta/agents/PO")
        self.assertEqual(po["retires"], ["mind/state.md"])
        vu = contenu(self.depot)
        self.assertNotIn("atelier/Beta/agents/PO/mind/state.md", vu)
        self.assertIn("atelier/Beta/fact/base.md", vu)
        self.assertIn("atelier/Beta/agents/QA/mind/state.md", vu, "QA non rechoisi : gardé tel quel")
        self.assertEqual(commits(self.depot), 2)

    def test_un_secret_n_entre_jamais_dans_le_depot(self):
        ecris(self.alpha, "brain/mind/porte-une-cle.md", "MARQUE-ESSAI\n")
        import coffre
        cles = lambda t: [("sorte-essai", 40, "abcd1234")] if "MARQUE-ESSAI" in t else []
        with mock.patch.object(coffre, "cles", side_effect=cles):
            r = self.prepare("Alpha")
        self.assertNotIn("atelier/Alpha/brain/mind/porte-une-cle.md", contenu(self.depot))
        self.assertNotIn("MARQUE-ESSAI", "".join(contenu(self.depot).values()))
        self.assertIn({"chemin": "brain/mind/porte-une-cle.md",
                       "motif": "clé en clair : sorte-essai (empreinte abcd1234)"}, r["unites"][0]["ecartes"])

    def test_le_depot_ne_peut_pas_etre_dans_l_atelier_ni_un_dossier_plein(self):
        with self.assertRaises(ValueError):
            sauvegarde.preparer(self.racine, os.path.join(self.alpha, "sauv"), ["Alpha"], self.maison, go=True)
        ecris(self.d, "plein/x.txt", "x\n")
        with self.assertRaises(ValueError):
            sauvegarde.preparer(self.racine, os.path.join(self.d, "plein"), ["Alpha"], self.maison, go=True)

    def test_une_cle_inconnue_est_dite(self):
        r = self.prepare("Alpha", "Fantome")
        self.assertEqual(r["inconnus"], ["Fantome"])
        self.assertEqual([u["cle"] for u in r["unites"]], ["Alpha"])

    def test_la_commande_rend_le_json(self):
        sortie = io.StringIO()
        with mock.patch.object(sys, "stdout", sortie):
            code = sauvegarde.main(["preparer", "--racine", self.racine, "--depot-local", self.depot,
                                    "--agents", "Alpha,compte", "--go", "--json"])
        self.assertEqual(code, 0)
        r = json.loads(sortie.getvalue())
        self.assertTrue(r["commit"])
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(sauvegarde.main(["preparer", "--racine", self.racine, "--json"]), 2)


class Restaurer(Base):

    def setUp(self):
        super().setUp()
        self.depot = os.path.join(self.d, "sauvegarde")
        sauvegarde.preparer(self.racine, self.depot, ["Alpha", "Beta/agents/PO", "compte"], self.maison, go=True)
        self.neuve = os.path.join(self.d, "neuve")
        self.maison2 = os.path.join(self.d, "maison2")
        os.makedirs(self.neuve)

    def restaure(self, cles=None, go=False):
        return sauvegarde.restaurer(self.depot, self.neuve, cles, self.maison2, go=go)

    def test_a_blanc_sur_un_poste_neuf_tout_est_a_creer_rien_n_est_ecrit(self):
        r = self.restaure()
        a = next(u for u in r["unites"] if u["cle"] == "Alpha")
        self.assertIn("CLAUDE.md", a["a_creer"])
        self.assertEqual(os.listdir(self.neuve), [])
        self.assertFalse(os.path.exists(self.maison2))

    def test_go_cree_puis_un_fichier_qui_differe_est_copie_avant_d_etre_remplace(self):
        self.restaure(go=True)
        cible = os.path.join(self.neuve, "Alpha", "brain", "mind", "todo.md")
        with open(cible, encoding="utf-8") as h:
            self.assertEqual(h.read(), "# todo\n")
        self.assertTrue(os.path.isfile(os.path.join(self.neuve, "Beta", "agents", "PO", "mind", "state.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.maison2, ".claude", "CLAUDE.md")))
        auto = os.path.join(sauvegarde.memoire_auto(self.maison2, os.path.join(self.neuve, "Alpha")), "MEMORY.md")
        with open(auto, encoding="utf-8") as h:
            self.assertEqual(h.read(), "- une leçon d'Alpha\n", "la mémoire automatique suit le nouveau chemin")
        with open(cible, "w", encoding="utf-8") as h:
            h.write("travail du jour\n")
        r = self.restaure(["Alpha"])
        self.assertEqual(r["unites"][0]["differents"], ["brain/mind/todo.md"])
        with open(cible, encoding="utf-8") as h:
            self.assertEqual(h.read(), "travail du jour\n", "TÉMOIN : à blanc, rien de remplacé")
        r = self.restaure(["Alpha"], go=True)
        copie = os.path.join(self.neuve, "Alpha", "brain", "mind", r["unites"][0]["copies_avant"][0].split("/")[-1])
        with open(copie, encoding="utf-8") as h:
            self.assertEqual(h.read(), "travail du jour\n", "l'existant est gardé à côté")
        with open(cible, encoding="utf-8") as h:
            self.assertEqual(h.read(), "# todo\n")

    def test_un_chemin_qui_remonte_est_refuse(self):
        m = os.path.join(self.depot, "sauvegarde.json")
        with open(m, encoding="utf-8") as h:
            d = json.load(h)
        d["unites"]["Alpha"]["fichiers"].append("../../hors.md")
        d["unites"]["../Evade"] = {"nom": "Evade", "fichiers": ["x.md"]}
        with open(m, "w", encoding="utf-8") as h:
            json.dump(d, h)
        r = self.restaure(go=True)
        a = next(u for u in r["unites"] if u["cle"] == "Alpha")
        self.assertIn("../../hors.md", a["refuses"])
        self.assertTrue(any(u.get("refuse") for u in r["unites"] if u["cle"] == "../Evade"))
        self.assertFalse(os.path.exists(os.path.join(self.d, "hors.md")))


def git(*a, cwd=None):
    return subprocess.run(["git"] + list(a), cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


TERME = "terme-interdit-essai"


class Envoyer(Base):

    def setUp(self):
        super().setUp()
        ecris(self.maison, ".claude/harnais-sauvegarde-mentions", "# une par ligne\n%s\n" % TERME)
        self.depot = os.path.join(self.d, "sauvegarde")
        self.distant = os.path.join(self.d, "distant.git")
        git("init", "-q", "--bare", "-b", "main", self.distant)
        self.prep = sauvegarde.preparer(self.racine, self.depot, ["Alpha"], self.maison, go=True)

    def envoie(self, vu=None, url=None, schemas=("https", "file")):
        return sauvegarde.envoyer(self.depot, self.distant if url is None else url, vu, self.maison, schemas)

    def journal(self):
        with open(os.path.join(self.depot, ".git", sauvegarde.JOURNAL_ENVOIS), encoding="utf-8") as h:
            return [json.loads(x) for x in h]

    def distant_vide(self):
        return subprocess.run(["git", "-C", self.distant, "rev-parse", "--verify", "-q", "main"],
                              capture_output=True).returncode != 0

    def test_premier_envoi_a_voir_puis_vu_part_puis_rien_de_neuf(self):
        r = self.envoie()
        self.assertEqual(r["etat"], "a_voir", r)
        self.assertTrue(r["premier"])
        self.assertEqual(r["arbre"], self.prep["arbre"], "l'arbre à montrer est celui que preparer a rendu")
        self.assertTrue(self.distant_vide(), "TÉMOIN : rien n'est parti sans être vu")
        r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "ok", r)
        self.assertEqual(git("-C", self.distant, "rev-parse", "main"), r["commit"])
        self.assertIsNone(r["prive"], "un chemin local n'est pas jugé public ou privé")
        r = self.envoie()
        self.assertEqual(r["etat"], "rien", "ensuite, plus de premier envoi : vu n'est plus exigé")
        self.assertFalse(r["premier"])

    def test_ce_qui_a_ete_vu_doit_etre_ce_qui_part(self):
        r = self.envoie(vu="0" * 40)
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("refaire l'aperçu", r["raison"])
        self.assertTrue(self.distant_vide())

    def test_un_distant_qui_a_avance_n_est_jamais_ecrase(self):
        self.envoie(vu=self.prep["arbre"])
        autre = os.path.join(self.d, "autre")
        git("clone", "-q", self.distant, autre)
        ecris(autre, "ailleurs.md", "un autre poste\n")
        git("-C", autre, "add", "-A")
        git("-C", autre, "-c", "user.name=e", "-c", "user.email=e@e.invalid", "commit", "-q", "-m", "x")
        git("-C", autre, "push", "-q", "origin", "main")
        tete = git("-C", self.distant, "rev-parse", "main")
        ecris(self.alpha, "brain/mind/todo.md", "# todo du jour\n")
        sauvegarde.preparer(self.racine, self.depot, ["Alpha"], self.maison, go=True)
        r = self.envoie()
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("jamais écrasé", r["raison"])
        self.assertEqual(git("-C", self.distant, "rev-parse", "main"), tete, "TÉMOIN : le distant n'a pas bougé")

    def test_adresse_absente_ou_pas_https_ou_sans_depot_refuse(self):
        self.assertEqual(self.envoie(url="")["etat"], "refuse")
        r = sauvegarde.envoyer(self.depot, self.distant, self.prep["arbre"], self.maison)
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("https", r["raison"], "par défaut, un chemin local n'est pas une adresse acceptée")
        self.assertEqual(sauvegarde.envoyer(os.path.join(self.d, "nulle-part"), self.distant)["etat"], "refuse")
        self.assertTrue(self.distant_vide())

    def detourne(self, ailleurs):
        """Une configuration globale qui envoie `distant` ailleurs, posée comme git la lit."""
        ecris(self.d, "gitconfig", '[url "%s"]\n\tinsteadOf = %s\n' % (
            ailleurs.replace("\\", "/"), self.distant.replace("\\", "/")))
        return os.path.join(self.d, "gitconfig")

    def test_une_configuration_globale_ne_detourne_pas_l_envoi(self):
        ailleurs = os.path.join(self.d, "ailleurs.git")
        git("init", "-q", "--bare", "-b", "main", ailleurs)
        f, url = self.detourne(ailleurs), self.distant.replace("\\", "/")
        # Le fichier que git trouve de lui-même, par la maison : aucune variable GIT_* à écarter.
        maison = os.path.join(self.d, "maison-git")
        with open(f, encoding="utf-8") as h:
            ecris(maison, ".gitconfig", h.read())
        for env in ({"HOME": maison}, {"GIT_CONFIG_GLOBAL": f}, {"GIT_CONFIG_SYSTEM": f},
                    {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "include.path", "GIT_CONFIG_VALUE_0": f}):
            with self.subTest(list(env)[0]), mock.patch.dict(os.environ, env):
                vu = subprocess.run(["git", "ls-remote", "--get-url", url], capture_output=True, text=True)
                self.assertIn("ailleurs.git", vu.stdout, "TÉMOIN : sans la garde, git est bien détourné")
                self.assertIn(self.envoie(vu=self.prep["arbre"], url=url)["etat"], ("ok", "rien"))
        self.assertFalse(self.distant_vide())
        self.assertNotEqual(subprocess.run(["git", "-C", ailleurs, "rev-parse", "--verify", "-q", "main"],
                                           capture_output=True).returncode, 0, "rien n'est arrivé ailleurs")

    def test_la_configuration_locale_est_une_liste_fermee(self):
        reglages = os.path.join(self.depot, ".git", "config")
        with open(reglages, "rb") as h:
            sains = h.read()
        for cle in ("url.x.insteadOf", "url.x.pushInsteadOf", "remote.origin.pushurl", "remote.autre.url",
                    "http.proxy", "http.sslVerify", "remote.origin.proxy", "include.path", "core.sshCommand",
                    "core.gitProxy", "core.worktree", "core.fsmonitor", "filter.x.clean", "extensions.worktreeConfig",
                    "credential.https://github.com.helper", "push.followTags"):
            with self.subTest(cle):
                git("config", "--file", reglages, cle, "ailleurs")
                r = self.envoie(vu=self.prep["arbre"])
                self.assertEqual(r["etat"], "refuse", cle)
                self.assertIn("non admis", r["raison"])
                self.assertFalse(os.path.exists(os.path.join(self.depot, sauvegarde.JOURNAL_ENVOIS)),
                                 "le journal ne se mêle pas à ce qui part")
                with self.assertRaises(ValueError):
                    sauvegarde.preparer(self.racine, self.depot, ["Alpha"], self.maison, go=True)
            with open(reglages, "wb") as h:
                h.write(sains)
        self.assertTrue(self.distant_vide())
        # TÉMOIN : ce que l'application règle passe.
        git("-C", self.depot, "config", "--local", "--replace-all", "credential.helper", "")
        git("-C", self.depot, "config", "--local", "--add", "credential.helper", "!false")
        git("-C", self.depot, "config", "--local", "remote.origin.url", self.distant)
        git("-C", self.depot, "config", "--local", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "ok", r["raison"])

    def test_l_identite_du_poste_ne_part_pas(self):
        ecris(self.d, "gitconfig", "[user]\n\tname = Une Personne\n\temail = une@personne.invalid\n")
        ecris(self.alpha, "brain/mind/todo.md", "# todo du jour\n")
        with mock.patch.dict(os.environ, {"GIT_CONFIG_GLOBAL": os.path.join(self.d, "gitconfig"),
                                          "GIT_AUTHOR_EMAIL": "une@personne.invalid"}):
            sauvegarde.preparer(self.racine, self.depot, ["Alpha"], self.maison, go=True)
        self.assertEqual(git("-C", self.depot, "log", "-1", "--format=%ae %ce"),
                         "sauvegarde@harnais.invalid sauvegarde@harnais.invalid")

    def test_une_origine_reglee_qui_differe_est_refusee(self):
        git("-C", self.depot, "remote", "add", "origin", os.path.join(self.d, "ailleurs.git"))
        r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("origine", r["raison"])
        git("-C", self.depot, "remote", "set-url", "origin", self.distant + "/")
        self.assertEqual(self.envoie(vu=self.prep["arbre"])["etat"], "ok", "la même adresse, à la barre près")

    def test_un_distant_lisible_sans_identifiant_est_refuse(self):
        with mock.patch.object(sauvegarde, "_lecture_anonyme", return_value=True):
            r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("public", r["raison"])
        self.assertIs(r["prive"], False)
        self.assertTrue(self.distant_vide())

    def test_sans_listes_locales_refuse(self):
        os.remove(os.path.join(self.maison, ".claude", "harnais-sauvegarde-mentions"))
        r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("listes locales absentes", r["raison"])
        self.assertTrue(self.distant_vide())

    def test_un_crochet_pose_un_fichier_depose_ou_un_commit_etranger_sont_refuses(self):
        crochet = ecris(self.depot, ".git/hooks/pre-push", "#!/bin/sh\nexit 0\n")
        r = self.envoie(vu=self.prep["arbre"])
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("pre-push", r["raison"])
        os.remove(crochet)
        depose = ecris(self.depot, "atelier/Alpha/depose.md", "déposé par un tiers\n")
        self.assertIn("changements", self.envoie(vu=self.prep["arbre"])["raison"])
        git("-C", self.depot, "add", "-A")
        git("-C", self.depot, "-c", "user.name=t", "-c", "user.email=t@t.invalid", "commit", "-q", "-m", "tiers")
        r = self.envoie()
        self.assertEqual(r["etat"], "refuse")
        self.assertIn("ne vient pas de la sauvegarde", r["raison"])
        self.assertTrue(self.distant_vide())
        self.assertTrue(os.path.isfile(depose))

    def test_chaque_tentative_est_journalisee_hors_de_ce_qui_part(self):
        self.envoie()
        self.envoie(vu=self.prep["arbre"])
        j = self.journal()
        self.assertEqual([x["etat"] for x in j], ["a_voir", "ok"])
        self.assertIn("atelier/Alpha/CLAUDE.md", j[1]["fichiers"])
        self.assertEqual(j[1]["commit"], self.prep["commit"])
        self.assertNotIn(sauvegarde.JOURNAL_ENVOIS, git("-C", self.distant, "ls-tree", "-r", "--name-only", "main"))

    def test_lecture_des_reponses_de_git(self):
        self.assertEqual(sauvegarde._classe(1, "", "fatal: unable to access 'https://h/x': Could not resolve host: h")[0],
                         "en_retard")
        etat, raison = sauvegarde._classe(128, "", "remote: Invalid username or password.\n"
                                                    "fatal: Authentication failed for 'https://moi:jeton-essai@h/x'")
        self.assertEqual(etat, "refuse")
        self.assertNotIn("jeton-essai", raison, "l'identifiant d'une adresse n'est jamais redit")
        self.assertEqual(sauvegarde._classe(0, "To x\n=\tHEAD:refs/heads/main\t[up to date]\nDone", "")[0], "rien")
        self.assertIsNone(sauvegarde._lecture_anonyme(self.distant), "pas d'https : on ne sait pas")
        self.assertEqual(sauvegarde._schema("https://h/x.git"), "https")
        self.assertEqual(sauvegarde._schema("git@h:x.git"), "ssh")
        self.assertEqual(sauvegarde._schema(self.distant), "file")

    def test_la_commande(self):
        with mock.patch.object(sys, "stderr", io.StringIO()):
            self.assertEqual(sauvegarde.main(["envoyer"]), 2)
        sortie = io.StringIO()
        with mock.patch.object(sys, "stdout", sortie):
            code = sauvegarde.main(["envoyer", "--depot-local", self.depot, "--url", "https://h.invalid/x.git",
                                    "--vu", self.prep["arbre"], "--json"])
        r = json.loads(sortie.getvalue())
        self.assertEqual(code, 1)
        self.assertEqual(r["etat"], "en_retard", "les gardes passent ; l'hôte ne se résout pas : la sauvegarde reste sur le poste")
        self.assertTrue(self.distant_vide())


class Gardes(Base):
    """Les gardes de preparer demandées par l'avis de sécurité (27-28/12) : exclusions du poste, mémoire
    locale, scan bloquant du contenu indexé, dépôt touché par un tiers."""

    def setUp(self):
        super().setUp()
        ecris(self.maison, ".claude/harnais-sauvegarde-mentions", "%s\n" % TERME)
        self.depot = os.path.join(self.d, "sauvegarde")

    def prepare(self, *cles):
        return sauvegarde.preparer(self.racine, self.depot, list(cles), self.maison, go=True)

    def test_brain_local_reste_sur_le_poste(self):
        ecris(self.alpha, "brain/local/a-moi.md", "local\n")
        u = self.unite(self.releve(), "Alpha")
        self.assertNotIn("brain/local/a-moi.md", self.chemins(u))
        self.assertIn({"chemin": "brain/local", "raison": sauvegarde.BRAIN_LOCAL_RAISON}, u["exclus"])

    def test_un_agent_exclu_par_le_poste_n_est_ni_lu_ni_prepare(self):
        ecris(self.maison, ".claude/harnais-sauvegarde-exclus", "# jamais\nbeta/agents/po\n")
        lus = []
        vrai = sauvegarde._juge
        with mock.patch.object(sauvegarde, "_juge", side_effect=lambda b, p, motifs=(): lus.append(p) or vrai(b, p, motifs)):
            u = self.unite(self.releve(), "Beta · PO")
        self.assertTrue(u["exclu_poste"])
        self.assertEqual(u["fichiers"], [])
        self.assertFalse(any(os.path.join("agents", "PO") in p for p in lus), "TÉMOIN : rien de PO n'est lu")
        r = self.prepare("Alpha", "Beta/agents/PO")
        self.assertEqual(r["exclus_poste"], ["Beta/agents/PO"])
        self.assertFalse(any(k.startswith("atelier/Beta") for k in contenu(self.depot)))

    def test_une_touche_au_scan_bloque_le_premier_commit_et_ne_laisse_rien(self):
        ecris(self.alpha, "brain/%s.md" % TERME, "contenu sans rien\n")
        r = self.prepare("Alpha")
        self.assertEqual(r["bloque"], [{"chemin": "atelier/Alpha/brain/%s.md" % TERME, "liste": "mentions du poste"},
                                       {"chemin": "sauvegarde.json", "liste": "mentions du poste"}],
                         "le chemin, et le manifeste qui le nomme")
        self.assertIsNone(r["commit"])
        self.assertEqual(commits(self.depot), 0)
        self.assertEqual(contenu(self.depot), {}, "rien d'écrit ne reste")
        self.assertEqual(sauvegarde._changes(self.depot), [])

    def test_une_touche_au_scan_remet_le_dernier_commit(self):
        premier = self.prepare("Alpha")
        avant = contenu(self.depot)
        ecris(self.alpha, "brain/%s.md" % TERME, "contenu sans rien\n")
        ecris(self.alpha, "brain/mind/todo.md", "# todo changé\n")
        r = self.prepare("Alpha")
        self.assertTrue(r["bloque"])
        self.assertEqual(contenu(self.depot), avant, "le dépôt revient au dernier commit")
        self.assertEqual(sauvegarde._changes(self.depot), [])
        self.assertEqual(r["arbre"], premier["arbre"])
        self.assertNotIn(TERME, json.dumps(r).replace("brain/%s.md" % TERME, ""), "le terme n'est redit que dans le chemin")

    def test_un_secret_vu_au_scan_bloque(self):
        import coffre
        ecris(self.alpha, "brain/mind/note.md", "MARQUE-ESSAI\n")
        appels = {"n": 0}

        def cles(t):   # le tri le laisse passer, le scan le voit : la seconde barrière tient seule
            if "MARQUE-ESSAI" in t:
                appels["n"] += 1
                return [("sorte-essai", 40, "abcd1234")] if appels["n"] > 2 else []
            return []
        with mock.patch.object(coffre, "cles", side_effect=cles):
            r = self.prepare("Alpha")
        self.assertIn({"chemin": "atelier/Alpha/brain/mind/note.md", "liste": "secret"}, r["bloque"])
        self.assertEqual(commits(self.depot), 0)

    def test_un_fichier_depose_ou_un_crochet_arrete_tout(self):
        self.prepare("Alpha")
        ecris(self.depot, "depose.md", "tiers\n")
        ecris(self.alpha, "brain/mind/todo.md", "# todo changé\n")
        with self.assertRaises(ValueError) as e:
            self.prepare("Alpha")
        self.assertIn("depose.md", str(e.exception))
        os.remove(os.path.join(self.depot, "depose.md"))
        ecris(self.depot, ".git/hooks/pre-commit", "#!/bin/sh\nexit 0\n")
        with self.assertRaises(ValueError) as e:
            self.prepare("Alpha")
        self.assertIn("pre-commit", str(e.exception))
        self.assertEqual(commits(self.depot), 1)

    def test_un_dossier_des_crochets_regle_localement_est_refuse(self):
        self.prepare("Alpha")
        vrai = sauvegarde._git

        def faux(depot, *a, **k):   # le réglage local lu, sans le poser pour de vrai
            if a[:3] == ("config", "--local", "--get"):
                return subprocess.CompletedProcess(a, 0, "\n", "")
            return vrai(depot, *a, **k)
        with mock.patch.object(sauvegarde, "_git", side_effect=faux):
            self.assertEqual(sauvegarde.crochets(self.depot), ["réglage core.hooksPath de la configuration locale"])
        self.assertEqual(sauvegarde.crochets(self.depot), [], "TÉMOIN : sans réglage, rien")

    def test_preparer_rend_l_arbre_et_le_contenu(self):
        r = self.prepare("Alpha")
        self.assertEqual(r["arbre"], git("-C", self.depot, "rev-parse", "HEAD^{tree}"))
        self.assertIn("atelier/Alpha/CLAUDE.md", r["contenu"])
        self.assertIn("sauvegarde.json", r["contenu"])
        r = self.prepare("Alpha")
        self.assertTrue(r["rien_de_neuf"])
        self.assertEqual(r["arbre"], git("-C", self.depot, "rev-parse", "HEAD^{tree}"))


if __name__ == "__main__":
    unittest.main()
