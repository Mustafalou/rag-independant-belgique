"""Limite de questions par jour, par visiteur et pour tout le site.

Chaque question coûte un petit appel aux modèles Azure. Sur une démo publique,
sans limite, un robot pourrait vider le budget en une nuit.

Les compteurs sont gardés en mémoire : ils repartent à zéro chaque jour, et aussi
quand le conteneur redémarre. C'est suffisant pour une démo avec un seul conteneur.
Pour plusieurs conteneurs, il faudrait un stockage partagé (par exemple Redis).
"""

import hashlib
import secrets
import threading
from collections import Counter
from collections.abc import Callable
from datetime import date


class LimitReached(Exception):
    def __init__(self, scope: str):
        super().__init__(scope)
        self.scope = scope  # "visiteur" ou "site"


class DailyLimiter:
    def __init__(self, per_visitor: int, total: int, today: Callable[[], date] = date.today):
        self.per_visitor = per_visitor
        self.total = total
        self._today = today
        self._day = today()
        self._counts: Counter[str] = Counter()
        self._lock = threading.Lock()  # plusieurs requêtes peuvent arriver en même temps

    def consume(self, visitor: str) -> int:
        """Compte une question. Renvoie le nombre de questions restantes pour ce visiteur."""
        with self._lock:
            if self._today() != self._day:
                self._day = self._today()
                self._counts.clear()
            if sum(self._counts.values()) >= self.total:
                raise LimitReached("site")
            if self._counts[visitor] >= self.per_visitor:
                raise LimitReached("visiteur")
            self._counts[visitor] += 1
            return self.per_visitor - self._counts[visitor]


# Sel tiré au hasard au démarrage : on ne garde jamais l'adresse IP en clair,
# et l'empreinte ne peut pas être recalculée depuis l'extérieur.
_SALT = secrets.token_bytes(16)


def visitor_id(ip: str) -> str:
    return hashlib.sha256(_SALT + ip.encode()).hexdigest()[:16]
