"""Shared fixtures: tiny hand-made applications, no Kaggle data needed."""
import os

import polars as pl
import psycopg
import pytest

from creditmind.ops.logs import request_id
from creditmind.storage.postgres import APP_ROLE, GRANTS, PostgresStore

DATABASE = os.environ.get("CREDITMIND_TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def restricted_role():
    """The API's limited login with its permissions. An existing password is left alone."""
    PostgresStore(DATABASE).create_tables()
    with psycopg.connect(DATABASE, autocommit=True) as connection:
        if not connection.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)).fetchone():
            connection.execute(f"CREATE ROLE {APP_ROLE} LOGIN")
        connection.execute(GRANTS)


@pytest.fixture(autouse=True)
def api_requests_use_the_restricted_role(request, monkeypatch):
    """In production the API cannot do everything the database owner can. Queries made while
    serving a request run as that login, so a missing permission fails here and not live."""
    if not DATABASE or "integration" not in str(request.path):
        return
    request.getfixturevalue("restricted_role")
    run = PostgresStore._run

    def as_the_api(self, work):
        if request_id.get() is None:  # test set-up and checks, not the API
            return run(self, work)

        def limited(connection):
            connection.execute(f"SET LOCAL ROLE {APP_ROLE}")  # until this transaction ends
            return work(connection)

        return run(self, limited)

    monkeypatch.setattr(PostgresStore, "_run", as_the_api)


@pytest.fixture
def raw_applications() -> pl.DataFrame:
    """Four raw rows with the columns the cleaner and feature builder use."""
    data = {
        "SK_ID_CURR": [1, 2, 3, 4],
        "TARGET": [0, 1, 0, 0],
        "CODE_GENDER": ["F", "M", "F", "M"],
        "AMT_INCOME_TOTAL": [100_000.0, 200_000.0, 50_000.0, 20_000_000.0],
        "AMT_CREDIT": [500_000.0, 400_000.0, 100_000.0, 100_000.0],
        "AMT_ANNUITY": [25_000.0, None, 5_000.0, 5_000.0],
        "AMT_GOODS_PRICE": [450_000.0, 400_000.0, 0.0, 100_000.0],
        "DAYS_BIRTH": [-14_610, -10_957, -21_915, -12_000],
        "DAYS_EMPLOYED": [-3_652, 365_243, -730, -100],
        "DAYS_REGISTRATION": [-1_000.0, -2_000.0, -3_000.0, -100.0],
        "DAYS_ID_PUBLISH": [-500, -600, -700, -100],
        "DAYS_LAST_PHONE_CHANGE": [-10.0, -20.0, None, -5.0],
        "CNT_CHILDREN": [0, 9, 1, 0],
        "CNT_FAM_MEMBERS": [2.0, 11.0, 3.0, 1.0],
        "EXT_SOURCE_1": [None, 0.4, 0.6, 0.5],
        "EXT_SOURCE_2": [0.5, None, 0.7, 0.5],
        "EXT_SOURCE_3": [0.3, 0.5, None, 0.5],
        "OCCUPATION_TYPE": ["Drivers", None, "Managers", "Drivers"],
        "OBS_30_CNT_SOCIAL_CIRCLE": [None, 1.0, 2.0, 0.0],
        "WEEKDAY_APPR_PROCESS_START": ["MONDAY", "SATURDAY", "SUNDAY", "FRIDAY"],
    }
    for i in range(2, 22):
        data[f"FLAG_DOCUMENT_{i}"] = [1 if i == 3 else 0, 0, 0, 0]
    return pl.DataFrame(data)
