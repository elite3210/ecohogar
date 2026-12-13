"""Conexión y esquema PostgreSQL."""
import os

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import logic

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuario(
  id_usuario SERIAL PRIMARY KEY, nombre TEXT NOT NULL, correo TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL, rol TEXT NOT NULL DEFAULT 'usuario' CHECK (rol IN ('usuario','admin')),
  estado BOOLEAN NOT NULL DEFAULT TRUE, fecha_creacion TIMESTAMPTZ NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS sesion(
  token_hash TEXT PRIMARY KEY, id_usuario INT NOT NULL REFERENCES usuario ON DELETE CASCADE,
  expira TIMESTAMPTZ NOT NULL);
CREATE TABLE IF NOT EXISTS hogar(
  id_hogar SERIAL PRIMARY KEY, id_usuario INT NOT NULL UNIQUE REFERENCES usuario ON DELETE CASCADE,
  nombre TEXT NOT NULL DEFAULT 'Mi hogar', zona_referencial TEXT, moneda TEXT NOT NULL DEFAULT 'PEN');
CREATE TABLE IF NOT EXISTS medidor(
  id_medidor SERIAL PRIMARY KEY, id_hogar INT NOT NULL REFERENCES hogar ON DELETE CASCADE,
  tipo TEXT NOT NULL CHECK (tipo IN ('agua','electricidad')), unidad TEXT NOT NULL, identificador TEXT,
  UNIQUE(id_hogar, tipo));
CREATE TABLE IF NOT EXISTS lectura(
  id_lectura SERIAL PRIMARY KEY, id_medidor INT NOT NULL REFERENCES medidor ON DELETE CASCADE,
  fecha DATE NOT NULL, valor NUMERIC(14,3) NOT NULL CHECK (valor >= 0),
  origen TEXT NOT NULL DEFAULT 'manual', observacion TEXT, creado TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE(id_medidor, fecha));
ALTER TABLE lectura ADD COLUMN IF NOT EXISTS clase TEXT NOT NULL DEFAULT 'recibo'
  CHECK (clase IN ('recibo','avance'));
CREATE TABLE IF NOT EXISTS tarifa(
  id_tarifa SERIAL PRIMARY KEY, id_hogar INT NOT NULL REFERENCES hogar ON DELETE CASCADE,
  tipo_servicio TEXT NOT NULL CHECK (tipo_servicio IN ('agua','electricidad')),
  valor_unitario NUMERIC(10,4) NOT NULL, cargo_fijo NUMERIC(10,2) NOT NULL DEFAULT 0,
  igv NUMERIC(5,2) NOT NULL DEFAULT 18, cargo_unitario_sin_igv NUMERIC(10,4) NOT NULL DEFAULT 0,
  vigencia_desde DATE NOT NULL, UNIQUE(id_hogar, tipo_servicio, vigencia_desde));
CREATE TABLE IF NOT EXISTS meta_consumo(
  id_meta SERIAL PRIMARY KEY, id_hogar INT NOT NULL REFERENCES hogar ON DELETE CASCADE,
  tipo_servicio TEXT NOT NULL CHECK (tipo_servicio IN ('agua','electricidad')),
  limite NUMERIC(14,3) NOT NULL CHECK (limite > 0), UNIQUE(id_hogar, tipo_servicio));
CREATE TABLE IF NOT EXISTS alerta(
  id_alerta SERIAL PRIMARY KEY, id_hogar INT NOT NULL REFERENCES hogar ON DELETE CASCADE,
  tipo TEXT NOT NULL, periodo TEXT NOT NULL, consumo NUMERIC(14,3) NOT NULL, limite NUMERIC(14,3) NOT NULL,
  fecha TIMESTAMPTZ NOT NULL DEFAULT now(), mensaje TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'nueva',
  UNIQUE(id_hogar, tipo, periodo));
CREATE TABLE IF NOT EXISTS preferencia(
  id_preferencia SERIAL PRIMARY KEY, id_usuario INT NOT NULL UNIQUE REFERENCES usuario ON DELETE CASCADE,
  umbral_variacion NUMERIC(5,2) NOT NULL DEFAULT 10);
CREATE TABLE IF NOT EXISTS recomendacion(
  id_recomendacion SERIAL PRIMARY KEY, categoria TEXT NOT NULL, texto TEXT NOT NULL,
  regla_asociada TEXT NOT NULL CHECK (regla_asociada IN ('incremento','general')), UNIQUE(categoria, texto));
CREATE TABLE IF NOT EXISTS recibo(
  id_recibo SERIAL PRIMARY KEY, id_hogar INT NOT NULL REFERENCES hogar ON DELETE CASCADE,
  tipo_servicio TEXT NOT NULL CHECK (tipo_servicio IN ('agua','electricidad')),
  periodo TEXT NOT NULL, importe NUMERIC(10,2), nombre_archivo TEXT NOT NULL, pdf BYTEA NOT NULL,
  subido TIMESTAMPTZ NOT NULL DEFAULT now(), UNIQUE(id_hogar, tipo_servicio, periodo));
CREATE TABLE IF NOT EXISTS encuesta(
  id_encuesta SERIAL PRIMARY KEY, id_usuario INT NOT NULL UNIQUE REFERENCES usuario ON DELETE CASCADE,
  respuestas INT[] NOT NULL, comentario TEXT, fecha TIMESTAMPTZ NOT NULL DEFAULT now());
"""

RECOMENDACIONES = [
    ("electricidad", "incremento", "Revisa si algún equipo de alto consumo (terma, plancha, horno o aire acondicionado) se usó más horas este periodo."),
    ("electricidad", "incremento", "Desenchufa cargadores y equipos en espera, sobre todo durante la noche."),
    ("electricidad", "incremento", "Programa la terma eléctrica solo para las horas en que la usas."),
    ("electricidad", "general", "Reemplaza los focos antiguos por focos LED."),
    ("electricidad", "general", "Aprovecha la luz natural y apaga las luces al salir de una habitación."),
    ("agua", "incremento", "Busca fugas: cierra todos los caños y verifica que el medidor no avance."),
    ("agua", "incremento", "Revisa la válvula del tanque del inodoro; una fuga silenciosa eleva el consumo."),
    ("agua", "incremento", "Reduce el tiempo de ducha y cierra la llave mientras te enjabonas."),
    ("agua", "general", "Lava ropa y vajilla con cargas completas."),
    ("agua", "general", "Riega las plantas temprano o al anochecer para evitar la evaporación."),
]

_pool = None


def pool():
    global _pool
    if _pool is None:
        _pool = ConnectionPool(os.environ["DATABASE_URL"], min_size=1, max_size=8,
                               kwargs={"row_factory": dict_row}, open=True)
    return _pool


def inicializar():
    with pool().connection() as c:
        c.execute(ESQUEMA)
        for cat, regla, texto in RECOMENDACIONES:
            c.execute("INSERT INTO recomendacion(categoria,regla_asociada,texto) VALUES(%s,%s,%s) ON CONFLICT DO NOTHING",
                      (cat, regla, texto))
        correo, clave = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
        if correo and clave:
            c.execute("INSERT INTO usuario(nombre,correo,password_hash,rol) VALUES('Administrador',%s,%s,'admin') "
                      "ON CONFLICT (correo) DO NOTHING", (correo, logic.hash_clave(clave)))
