from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import production_errors, sales_window_end_mode
from app.main import inventory_rows, overview, sales_summary, sales_trends
from app.models import Base, Inventory, Product, Sale, Supplier
from test_security_config import secure_environment

LAST_SALE = date.today() - timedelta(days=100)


@pytest.fixture
def db(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("SALES_WINDOW_END", raising=False)
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        session.add(Supplier(supplier_id="SUP-1", supplier_name="Supplier", lead_time_days=5, reliability=0.9))
        session.add(Product(product_id="SKU-1", product_name="Rice", category="Pantry", unit_price=10,
                            supplier_id="SUP-1", lead_time_days=5, reorder_threshold=10, status="active"))
        session.add(Inventory(product_id="SKU-1", available_stock=6, reserved_stock=0))
        session.flush()
        yield session


def add_sales(db, last_day, days=10):
    for offset in range(days):
        db.add(Sale(transaction_id=f"TX-{last_day}-{offset}", product_id="SKU-1", quantity_sold=3,
                    transaction_date=last_day - timedelta(days=offset), revenue=30))
    db.flush()


def test_development_window_ends_on_latest_sale(db):
    add_sales(db, LAST_SALE)
    row = inventory_rows(db)[0]
    assert row["daily"] == 1 and row["sales_days"] == 10 and row["risk"] == "High Risk"
    assert sales_summary(db)["units_30d"] == 30
    assert [item["date"] for item in sales_trends(3, db)] == [
        (LAST_SALE - timedelta(days=offset)).isoformat() for offset in (2, 1, 0)]
    for body in (overview(db), sales_summary(db)):
        assert body["data_as_of"] == body["window_end"] == LAST_SALE.isoformat()


def test_today_window_excludes_old_sales_but_still_reports_data_date(db, monkeypatch):
    monkeypatch.setenv("SALES_WINDOW_END", "today")
    add_sales(db, LAST_SALE)
    row = inventory_rows(db)[0]
    assert row["daily"] == 0 and row["risk"] == "Insufficient history"
    assert sales_summary(db)["units_30d"] == 0 and sales_trends(30, db) == []
    for body in (overview(db), sales_summary(db)):
        assert body["data_as_of"] == LAST_SALE.isoformat()
        assert body["window_end"] == date.today().isoformat()


def test_window_covers_exactly_thirty_dates(db):
    add_sales(db, LAST_SALE, days=40)
    row = inventory_rows(db)[0]
    assert row["sales_days"] == 30 and row["daily"] == 3
    summary = sales_summary(db)
    assert summary["units_30d"] == 90 and summary["avg_daily_units"] == 3
    trends = sales_trends(30, db)
    assert len(trends) == 30 and sum(item["units"] for item in trends) == summary["units_30d"]


def test_future_dated_sale_does_not_move_the_window(db):
    add_sales(db, LAST_SALE)
    add_sales(db, date.today() + timedelta(days=30), days=1)
    assert overview(db)["window_end"] == LAST_SALE.isoformat()


def test_empty_sales_table_falls_back_to_today(db):
    body = overview(db)
    assert body["data_as_of"] is None and body["window_end"] == date.today().isoformat()


def test_mode_defaults_follow_environment():
    assert sales_window_end_mode({}) == "latest_sale"
    assert sales_window_end_mode({"APP_ENV": "production"}) == "today"
    assert sales_window_end_mode({"SALES_WINDOW_END": ""}) == "latest_sale"
    with pytest.raises(ValueError, match="SALES_WINDOW_END"):
        sales_window_end_mode({"SALES_WINDOW_END": "yesterday"})


def test_production_requires_today():
    env = secure_environment()
    assert production_errors(env) == []
    assert production_errors({**env, "SALES_WINDOW_END": "today"}) == []
    assert production_errors({**env, "SALES_WINDOW_END": "latest_sale"}) == [
        "SALES_WINDOW_END=today is required in production"]
    assert any("SALES_WINDOW_END must be" in error for error in production_errors({**env, "SALES_WINDOW_END": "x"}))
