"""Database session management and initial reference data seed from `data/`."""

from __future__ import annotations

import csv
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.db.orm_models import (
    AccessorialRuleORM,
    Base,
    CustomerORM,
    FuelIndexORM,
    TariffORM,
    ZoneMappingORM,
)

settings = get_settings()

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def get_db_session() -> Iterator[Session]:
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_and_seed_db(force_reload: bool = False, custom_data_dir: Path | None = None) -> dict[str, int]:
    """Create tables and seed reference pricing tables from JSON/CSV files."""
    Base.metadata.create_all(bind=engine)
    data_dir = custom_data_dir or settings.data_dir
    counts: dict[str, int] = {}

    with get_db_session() as db:
        has_tariffs = db.scalar(select(TariffORM.tariff_id).limit(1)) is not None
        if has_tariffs and not force_reload:
            return {"already_seeded": 1}

        if force_reload:
            db.query(CustomerORM).delete()
            db.query(TariffORM).delete()
            db.query(ZoneMappingORM).delete()
            db.query(FuelIndexORM).delete()
            db.query(AccessorialRuleORM).delete()
            db.flush()

        customers_data = json.loads((data_dir / "customers.json").read_text(encoding="utf-8"))
        for c in customers_data:
            db.merge(
                CustomerORM(
                    customer_id=c["customer_id"],
                    customer_name=c["customer_name"],
                    currency=c.get("currency", "USD"),
                    active=bool(c.get("active", True)),
                    default_service_level=c.get("default_service_level", "STANDARD"),
                    tariff_id=c.get("tariff_id"),
                )
            )
        counts["customers"] = len(customers_data)

        tariffs_data = json.loads((data_dir / "tariffs.json").read_text(encoding="utf-8"))
        for t in tariffs_data:
            db.merge(
                TariffORM(
                    tariff_id=t["tariff_id"],
                    customer_id=t["customer_id"],
                    version=t["version"],
                    effective_from=t["effective_from"],
                    effective_to=t["effective_to"],
                    currency=t.get("currency", "USD"),
                    service_level=t["service_level"].upper(),
                    dimensional_divisor=float(t.get("dimensional_divisor", 139)),
                    rounding_rule=t.get("rounding_rule", "CEILING"),
                    discount_percentage=float(t.get("discount_percentage", 0.0)),
                    minimum_charge=float(t.get("minimum_charge", 0.0)),
                    fuel_applicable=bool(t.get("fuel_applicable", True)),
                    weight_breaks_json=t["weight_breaks"],
                )
            )
        counts["tariffs"] = len(tariffs_data)

        with open(data_dir / "zone_table.csv", encoding="utf-8") as zf:
            zone_rows = list(csv.DictReader(zf))
            for row in zone_rows:
                db.add(
                    ZoneMappingORM(
                        origin_prefix=row["origin_prefix"].strip(),
                        destination_prefix=row["destination_prefix"].strip(),
                        zone=int(row["zone"]),
                        source_rule=row["source_rule"].strip(),
                    )
                )
        counts["zones"] = len(zone_rows)

        fuel_data = json.loads((data_dir / "fuel_index.json").read_text(encoding="utf-8"))
        fuel_list = fuel_data if isinstance(fuel_data, list) else [fuel_data]
        for f_item in fuel_list:
            db.merge(
                FuelIndexORM(
                    fuel_index_id=f_item["fuel_index_id"],
                    effective_date=f_item["effective_date"],
                    fuel_percentage=float(f_item["fuel_percentage"]),
                    currency=f_item.get("currency", "USD"),
                    source=f_item.get("source", "Fuel index"),
                    rule_id=f_item["rule_id"],
                )
            )
        counts["fuel_indices"] = len(fuel_list)

        acc_data = json.loads((data_dir / "accessorial_rules.json").read_text(encoding="utf-8"))
        for a in acc_data:
            db.merge(
                AccessorialRuleORM(
                    accessorial_code=a["accessorial_code"],
                    description=a["description"],
                    amount=float(a["amount"]),
                    eligibility_json=a["eligibility"],
                    fuel_applicable=bool(a.get("fuel_applicable", False)),
                    requires_human_review=bool(a.get("requires_human_review", False)),
                    rule_id=a["rule_id"],
                )
            )
        counts["accessorial_rules"] = len(acc_data)

    return counts
