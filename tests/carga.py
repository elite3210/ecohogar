"""Prueba de rendimiento (Locust) contra el entorno de calidad. Calcula también el índice Apdex."""
import itertools
import json
import os
import uuid
from datetime import date, timedelta

from locust import HttpUser, between, events, task

T = 0.5  # umbral Apdex en segundos
tiempos = []


@events.request.add_listener
def anotar(response_time, exception, **kw):
    tiempos.append((response_time / 1000, exception is None))


@events.quitting.add_listener
def resumen(environment, **kw):
    s = environment.stats.total
    sat = sum(1 for t, ok in tiempos if ok and t <= T)
    tol = sum(1 for t, ok in tiempos if ok and T < t <= 4 * T)
    r = {"usuarios": int(os.environ["USUARIOS"]), "solicitudes": s.num_requests, "fallos": s.num_failures,
         "p50_ms": s.get_response_time_percentile(0.5), "p95_ms": s.get_response_time_percentile(0.95),
         "max_ms": round(s.max_response_time), "promedio_ms": round(s.avg_response_time),
         "rps": round(s.total_rps, 2), "error_pct": round(s.fail_ratio * 100, 2),
         "apdex": round((sat + tol / 2) / max(len(tiempos), 1), 3)}
    open(f"/out/carga_{r['usuarios']}.json", "w").write(json.dumps(r, indent=1))
    print(json.dumps(r))


class Hogar(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        self.client.headers["X-Requested-With"] = "app"
        self.client.post("/api/registro", json={"nombre": "Carga", "correo": f"c-{uuid.uuid4().hex[:10]}@prueba.pe", "clave": "Prueba12345"})
        self.n = itertools.count(1)

    @task(4)
    def panel(self):
        self.client.get("/api/panel")
        self.client.get("/api/proyeccion")

    @task(3)
    def historial(self):
        self.client.get("/api/lecturas?servicio=electricidad", name="/api/lecturas (historial)")

    @task(2)
    def costo(self):
        self.client.get("/api/costo")

    @task(2)
    def registrar(self):
        n = next(self.n)
        self.client.post("/api/lecturas", json={"servicio": "electricidad", "valor": n * 10,
                                                "fecha": str(date(2024, 1, 1) + timedelta(n))})

    @task(1)
    def portada(self):
        self.client.get("/")
