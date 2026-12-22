"""Enjeksiyonun hedeflenen anda gerçekleştiğini gösteren kanıtların değerlendirilmesi.

Dışlama ölçütleri sonuçlardan önce belirlenmiştir ve yalnız burada tanımlıdır.
"""

from dataclasses import asdict, dataclass

from dtqlab.config import FaultPoint, FaultType, RunConfig


@dataclass(frozen=True)
class TargetEvidence:
    """Arızadan hemen önce, birbirinden bağımsız kaynaklardan okunan durum."""

    logical_job_id: str
    first_worker: str
    pid: int
    unacked_in_broker: bool
    committed_rows: int


def check_before_fault(run: RunConfig, evidence: list[TargetEvidence]) -> list[str]:
    """Arıza uygulanmadan önce sağlanmayan koşulların listesi; boşsa enjeksiyon uygundur."""
    problems = []
    if len(evidence) != run.targets:
        problems.append(f"bariyere {len(evidence)}/{run.targets} hedef ulaştı")
    if len({e.pid for e in evidence}) != len(evidence):
        problems.append("hedefler farklı çocuk süreçlerde değil")
    expected_rows = 1 if run.fault_point is FaultPoint.AFTER_COMMIT else 0
    for item in evidence:
        name = item.logical_job_id
        if item.first_worker != "A":
            problems.append(f"{name}: ilk alan worker {item.first_worker}")
        if item.unacked_in_broker is not run.acks_late:
            problems.append(f"{name}: broker'daki onay durumu yapılandırmayla uyuşmuyor")
        if item.committed_rows != expected_rows:
            problems.append(f"{name}: {item.committed_rows} kalıcı satır var, {expected_rows} bekleniyordu")
    return problems


def check_after_fault(run: RunConfig, late_events: list[tuple[str, str]], worker_a_running: bool) -> list[str]:
    """Hedefin ilk denemesi arızadan sonra ilerlediyse pencere kaçırılmış demektir."""
    problems = [f"{job}: arızadan sonra ilk denemede '{event}' görüldü" for job, event in late_events]
    if run.fault_type is FaultType.CONTAINER_KILL and worker_a_running:
        problems.append("Worker A konteyneri durmadı")
    if run.fault_type is FaultType.CHILD_KILL and not worker_a_running:
        problems.append("F1 sırasında Worker A konteyneri de durdu")
    return problems


def as_details(evidence: list[TargetEvidence]) -> list[dict]:
    return [asdict(e) for e in evidence]
