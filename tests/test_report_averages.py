"""The report's month-by-month totals (for the graph) and its averages."""

from datetime import date

import pytest

from crm import activity, config, db, manage, tags

TODAY = date(2026, 12, 4)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CRM_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CRM_INSECURE_DEV", "1")
    settings = config.load()
    conn = db.connect(settings)
    yield conn
    conn.close()


def _month(conn, cid, month, sent, received):
    conn.execute("INSERT INTO contact_activity (contact_id, month, sent, received) VALUES (?, ?, ?, ?)",
                 (cid, month, sent, received))


def test_monthly_totals_and_averages(env):
    conn = env
    a = manage.add_contact(conn, "Maya Chen", "+12065550111")
    b = manage.add_contact(conn, "Jordan Lee", "+12065550112")
    manage.add_contact(conn, "Quiet Person", "+12065550113")         # no activity: not in the averages
    _month(conn, a, "2026-11", 10, 8)
    _month(conn, a, "2026-12", 2, 1)
    _month(conn, b, "2026-11", 4, 6)
    conn.execute("INSERT INTO call_days (contact_id, day, outgoing, incoming) VALUES (?, '2026-11-20', 2, 1)", (a,))
    conn.commit()
    r = activity.report(conn, TODAY, count=2)
    assert [m["month"] for m in r["monthly"]] == ["2026-11", "2026-12"]
    assert r["monthly"][0] == {"month": "2026-11", "sent": 14, "received": 14, "calls": 3}
    assert r["monthly"][1] == {"month": "2026-12", "sent": 2, "received": 1, "calls": 0}
    avg = r["averages"]
    # 2 people in touch over 2 months: 16 sent / 4, 15 received / 4, 3 calls / 4
    assert (avg["sent_per_month"], avg["received_per_month"], avg["calls_per_month"]) == (4.0, 3.8, 0.8)


def test_a_tag_narrows_the_graph_and_averages(env):
    conn = env
    a = manage.add_contact(conn, "Maya Chen", "+12065550111")
    b = manage.add_contact(conn, "Jordan Lee", "+12065550112")
    _month(conn, a, "2026-12", 6, 6)
    _month(conn, b, "2026-12", 1, 1)
    conn.commit()
    tags.tag_contacts(conn, "family", [a])
    r = activity.report(conn, TODAY, count=1, tag="family")
    assert r["monthly"] == [{"month": "2026-12", "sent": 6, "received": 6, "calls": 0}]
    assert r["averages"]["sent_per_month"] == 6.0


def test_no_activity_means_no_averages(env):
    conn = env
    manage.add_contact(conn, "Quiet Person", "+12065550113")
    avg = activity.report(conn, TODAY, count=3)["averages"]
    assert avg == {"you_start": None, "sent_per_month": None, "received_per_month": None, "calls_per_month": None}

