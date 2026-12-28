# -*- coding: utf-8 -*-
"""Un seul écrivain à la fois : un verrou du SYSTÈME sur un fichier.

Tenu par le processus, il tombe avec lui : un arrêt brutal ne laisse aucun
verrou à effacer à la main. Le fichier, lui, reste ; c'est le verrou qui compte.

    with verrou.pris(chemin) as tenu:
        if not tenu: …quelqu'un d'autre écrit…
"""
import contextlib


@contextlib.contextmanager
def pris(chemin):
    """Rend True si le verrou est tenu, False s'il l'est déjà ailleurs.
    Laisse passer l'OSError d'un dossier où l'on ne peut pas écrire."""
    h = open(chemin, "a+b")
    try:
        try:
            _prend(h)
        except OSError:
            yield False
            return
        try:
            yield True
        finally:
            _rend(h)
    finally:
        h.close()


try:
    import msvcrt

    def _prend(h):
        h.seek(0)
        msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)

    def _rend(h):
        h.seek(0)
        msvcrt.locking(h.fileno(), msvcrt.LK_UNLCK, 1)
except ImportError:
    import fcntl

    def _prend(h):
        fcntl.flock(h.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _rend(h):
        fcntl.flock(h.fileno(), fcntl.LOCK_UN)
