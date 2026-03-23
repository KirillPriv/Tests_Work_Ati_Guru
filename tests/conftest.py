from collections.abc import Generator
from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import create_app, get_bank_client, get_db
from app.bank.client import BankApiClient, BankCheckResponse, BankStartResponse
from app.database import Base
from app.models import Order


class FakeBankClient(BankApiClient):
    def __init__(self) -> None:
        self.started: list[tuple[str, Decimal]] = []
        self.check_payload: BankCheckResponse | None = None

    def start_payment(self, order_number: str, amount: Decimal) -> BankStartResponse:
        self.started.append((order_number, amount))
        return BankStartResponse(external_payment_id=f"bank-{order_number}-{len(self.started)}")

    def check_payment(self, external_payment_id: str) -> BankCheckResponse:
        if self.check_payload is None:
            raise AssertionError("check_payload must be prepared in test")
        return self.check_payload


@pytest.fixture()
def session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite://",
        future=True,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    db.add_all(
        [
            Order(number="ORD-1", total_amount=Decimal("1000.00")),
            Order(number="ORD-2", total_amount=Decimal("500.00")),
        ]
    )
    db.commit()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def fake_bank_client() -> FakeBankClient:
    return FakeBankClient()


@pytest.fixture()
def client(session: Session, fake_bank_client: FakeBankClient) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_db() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_bank_client] = lambda: fake_bank_client

    with TestClient(app) as test_client:
        yield test_client
