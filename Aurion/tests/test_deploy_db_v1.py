"""Tests for production deployment files: PostgreSQL schema and docker-compose.prod.yml."""
from pathlib import Path


DB_SQL = Path("deploy/db_init.sql")
COMPOSE_PROD = Path("docker-compose.prod.yml")


# ---- db_init.sql ----

def test_db_init_sql_exists():
    assert DB_SQL.exists(), "deploy/db_init.sql must exist"


def test_db_init_has_users_table():
    assert "CREATE TABLE IF NOT EXISTS users" in DB_SQL.read_text(encoding="utf-8")


def test_db_init_has_sessions_table():
    assert "CREATE TABLE IF NOT EXISTS sessions" in DB_SQL.read_text(encoding="utf-8")


def test_db_init_has_orders_table():
    assert "CREATE TABLE IF NOT EXISTS orders" in DB_SQL.read_text(encoding="utf-8")


def test_db_init_has_referrals_table():
    assert "CREATE TABLE IF NOT EXISTS referrals" in DB_SQL.read_text(encoding="utf-8")


def test_db_init_has_indices():
    src = DB_SQL.read_text(encoding="utf-8")
    assert "CREATE INDEX IF NOT EXISTS" in src, "db_init.sql must define indices"


# ---- docker-compose.prod.yml ----

def test_compose_prod_exists():
    assert COMPOSE_PROD.exists(), "docker-compose.prod.yml must exist"


def test_compose_prod_has_postgres():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "postgres:" in src, "docker-compose.prod.yml must include PostgreSQL service"


def test_compose_prod_has_nginx():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "nginx:" in src, "docker-compose.prod.yml must include nginx service"


def test_compose_prod_has_certbot():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "certbot" in src, "docker-compose.prod.yml must include certbot for SSL"


def test_compose_prod_references_db_init():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "db_init.sql" in src, "docker-compose.prod.yml must mount db_init.sql"


def test_compose_prod_healthcheck():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "pg_isready" in src, "PostgreSQL service must have pg_isready healthcheck"


def test_compose_prod_postgres_data_volume():
    src = COMPOSE_PROD.read_text(encoding="utf-8")
    assert "postgres_data" in src, "Must define postgres_data volume for persistence"
