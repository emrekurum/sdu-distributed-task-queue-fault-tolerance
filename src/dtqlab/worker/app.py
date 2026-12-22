"""Celery uygulaması. Koşunun parametreleri DTQ_RUN_CONFIG ortam değişkeninden okunur."""

import os
import platform

import billiard
import celery
import kombu
import redis
from celery import Celery
from celery.signals import worker_process_init, worker_ready

from dtqlab.config import ENDPOINTS, RunConfig
from dtqlab.db.connection import business_connection, observation_connection
from dtqlab.db.records import log_event

WORKER_NAME = os.environ.get("DTQ_WORKER", "?")


def build_app(run: RunConfig) -> Celery:
    """Hem üretici hem worker aynı ayarlarla kurulur."""
    app = Celery("dtqlab", broker=ENDPOINTS.redis_url, include=["dtqlab.worker.tasks"])
    app.conf.update(
        task_acks_late=run.acks_late,
        task_reject_on_worker_lost=run.reject_on_worker_lost,
        # Celery 5.7'de gelen seçenek ayrı bir yeniden yayımlama yoludur; deneyde kapalı tutulur.
        task_retry_on_worker_lost=False,
        task_ignore_result=True,
        task_default_queue=run.queue,
        task_create_missing_queues=True,
        worker_prefetch_multiplier=run.prefetch_multiplier,
        worker_concurrency=run.concurrency,
        worker_hijack_root_logger=False,
        broker_connection_retry_on_startup=True,
        broker_transport_options={
            "visibility_timeout": run.visibility_timeout_s,
            "unacked_restore_interval": run.restore_interval_s,
            "unacked_restore_throttle": run.restore_throttle,
            "global_keyprefix": run.key_prefix,
        },
    )
    return app


RUN = RunConfig.from_json(os.environ["DTQ_RUN_CONFIG"]) if "DTQ_RUN_CONFIG" in os.environ else None
app = build_app(RUN) if RUN else Celery("dtqlab")


@worker_process_init.connect
def open_child_connections(**_: object) -> None:
    """Bağlantı kurma maliyeti ilk göreve yansımasın."""
    observation_connection()
    business_connection()


@worker_ready.connect
def report_effective_config(sender, **_: object) -> None:
    """Yürürlükteki ayarları, dosyadan değil çalışan uygulamadan okuyup kaydeder."""
    task = sender.app.tasks["dtqlab.process_document"]
    log_event(
        RUN.run_id,
        WORKER_NAME,
        "worker_ready",
        hostname=sender.hostname,
        container=platform.node(),
        pid=os.getpid(),
        acks_late=task.acks_late,
        reject_on_worker_lost=bool(task.reject_on_worker_lost),
        retry_on_worker_lost=bool(task.retry_on_worker_lost),
        max_retries=task.max_retries,
        concurrency=sender.app.conf.worker_concurrency,
        prefetch_multiplier=sender.app.conf.worker_prefetch_multiplier,
        transport_options=dict(sender.app.conf.broker_transport_options),
        versions={
            "python": platform.python_version(),
            "celery": celery.__version__,
            "kombu": kombu.__version__,
            "billiard": billiard.__version__,
            "redis_py": redis.__version__,
        },
    )
