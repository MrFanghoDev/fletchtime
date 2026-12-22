"""Adresse à donner aux autres appareils du réseau."""

from __future__ import annotations

import socket


def local_ip() -> str:
    """Adresse IP de cet appareil sur le réseau local, ``127.0.0.1`` à défaut.
    Marche sans Internet : un « connect » UDP ne consulte que la table de
    routage, rien n'est envoyé."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()
