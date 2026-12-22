"""Süreç ve iş parçacığı başına PostgreSQL bağlantıları.

Prefork çocukları ana sürecin soketini kullanmamalıdır. Bağlantılar bu yüzden süreç
kimliğiyle saklanır; çocuk, miras aldığı bağlantıyı kapatmadan kendi bağlantısını açar.
"""

import os
import threading
from importlib.resources import files

import psycopg

from dtqlab.config import ENDPOINTS

_connections: dict[tuple[int, int, str], psycopg.Connection] = {}


def observation_connection() -> psycopg.Connection:
    """Gözlem kayıtları: iş transaction'ından ayrı, her satırı kendiliğinden commit eden bağlantı.

    synchronous_commit kapalıdır. Kayıt, worker'ın ölümünden etkilenmez; yalnız PostgreSQL'in
    kendisi çökerse son satırlar yitebilir ve bu durum deneyin kapsamı dışındadır.
    """
    return _get("observation", autocommit=True, options="-c synchronous_commit=off")


def business_connection() -> psycopg.Connection:
    """İş etkisinin yazıldığı, dayanıklı commit kullanan bağlantı."""
    return _get("business", autocommit=False, options="-c synchronous_commit=on")


def _get(role: str, *, autocommit: bool, options: str) -> psycopg.Connection:
    key = (os.getpid(), threading.get_ident(), role)
    connection = _connections.get(key)
    if connection is None or connection.closed:
        connection = psycopg.connect(
            ENDPOINTS.postgres_dsn,
            autocommit=autocommit,
            options=options,
            application_name=f"dtq-{role}",
        )
        _connections[key] = connection
    return connection


def apply_schema() -> None:
    sql = files("dtqlab.db").joinpath("schema.sql").read_text(encoding="utf-8")
    with psycopg.connect(ENDPOINTS.postgres_dsn, autocommit=True) as connection:
        connection.execute(sql)
