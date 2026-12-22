"""Koşuya özel Worker A ve Worker B konteynerlerinin yönetimi.

Yalnız bu deneyin etiketini taşıyan konteynerlere dokunulur; Docker genelinde temizlik yapılmaz.
"""

from docker.models.containers import Container

import docker
from dtqlab.config import ENDPOINTS, RunConfig

LABEL = "com.dtqlab.run"

# Hedef süreçlerin gerçekten worker ana sürecinin (PID 1) çocukları olduğunu doğrular, hepsini
# SIGKILL ile durdurur ve tam uygulama anını ortak monotonik saatle yazar.
_KILL_SCRIPT = """
import os, signal, sys, time
pids = [int(p) for p in sys.argv[1:]]
for pid in pids:
    with open(f"/proc/{pid}/stat") as f:
        parent = int(f.read().rsplit(")", 1)[1].split()[1])
    if parent != 1:
        sys.exit(f"{pid} worker'in cocugu degil (ust surec {parent})")
at = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
for pid in pids:
    os.kill(pid, signal.SIGKILL)
print(at)
"""


class WorkerPool:
    """Bir koşunun iki worker konteyneri."""

    def __init__(self, run: RunConfig):
        self._run = run
        self._client = docker.from_env()
        self.containers: dict[str, Container] = {}

    def image_id(self) -> str:
        """Etiket değişebildiği için kayda imajın içerik kimliği yazılır."""
        return self._client.images.get(ENDPOINTS.image).id

    def start(self, worker: str, queue: str) -> Container:
        container = self._client.containers.run(
            ENDPOINTS.image,
            entrypoint=["celery"],
            command=[
                "-A",
                "dtqlab.worker.app",
                "worker",
                "-n",
                f"{worker}@%h",
                "-Q",
                queue,
                "-l",
                "WARNING",
                "--without-gossip",
                "--without-mingle",
            ],
            name=f"dtq-lab-{self._run.run_id}-{worker}".lower(),
            hostname=f"worker-{worker.lower()}",
            network=ENDPOINTS.network,
            environment={"DTQ_RUN_CONFIG": self._run.to_json(), "DTQ_WORKER": worker, "C_FORCE_ROOT": "1"},
            labels={LABEL: self._run.run_id},
            detach=True,
        )
        self.containers[worker] = container
        return container

    def kill_children(self, worker: str, pids: list[int]) -> int:
        """F1: hedef görevleri yürüten prefork çocuklarını durdurur, uygulama anını döndürür."""
        result = self.containers[worker].exec_run(["python", "-I", "-S", "-c", _KILL_SCRIPT, *map(str, pids)])
        output = result.output.decode().strip()
        if result.exit_code != 0:
            raise RuntimeError(f"F1 uygulanamadı: {output}")
        return int(output)

    def kill_container(self, worker: str) -> None:
        """F2: konteynerin tamamını SIGKILL ile durdurur."""
        container = self.containers[worker]
        container.kill(signal="SIGKILL")
        container.wait(timeout=10)

    def restart(self, worker: str) -> None:
        self.containers[worker].start()

    def is_running(self, worker: str) -> bool:
        container = self.containers[worker]
        container.reload()
        return container.status == "running"

    def logs(self, worker: str) -> str:
        return self.containers[worker].logs(tail=200).decode(errors="replace")

    def remove(self) -> None:
        for container in self.containers.values():
            container.remove(force=True)
        self.containers.clear()


def remove_stale_workers() -> int:
    """Yarıda kesilmiş koşulardan kalan, bu deneye ait worker'ları kaldırır."""
    stale = docker.from_env().containers.list(all=True, filters={"label": LABEL})
    for container in stale:
        container.remove(force=True)
    return len(stale)
