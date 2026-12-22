"""ACK ve reject çağrılarını ana worker sürecinde gözleyen istek sınıfı."""

from celery.worker.request import Request

from dtqlab.db.records import log_event
from dtqlab.worker import app as worker_app


class ObservedRequest(Request):
    """Davranışı değiştirmez; çağrı tamamlandıktan sonra olay yazar.

    Bu olay worker'ın onayı gönderdiğini gösterir. Broker tarafındaki durum ayrıca Redis'ten
    okunur (bkz. harness/broker.py).
    """

    def acknowledge(self):
        already = self.acknowledged
        super().acknowledge()
        if not already:
            self._record("ack_sent")

    def reject(self, requeue=False):
        already = self.acknowledged
        super().reject(requeue=requeue)
        if not already:
            self._record("reject_sent", requeue=requeue)

    def _record(self, event, **details):
        log_event(
            worker_app.RUN.run_id,
            worker_app.WORKER_NAME,
            event,
            logical_job_id=self.kwargs.get("logical_job_id"),
            task_id=self.id,
            **details,
        )
