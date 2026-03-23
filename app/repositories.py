from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Order, Payment


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[Order]:
        stmt = select(Order).options(joinedload(Order.payments)).order_by(Order.id)
        return list(self.session.scalars(stmt).unique())

    def get(self, order_id: int) -> Order | None:
        stmt = (
            select(Order)
            .options(joinedload(Order.payments).joinedload(Payment.bank_payment))
            .where(Order.id == order_id)
        )
        return self.session.scalars(stmt).unique().one_or_none()


class PaymentRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, payment_id: int) -> Payment | None:
        stmt = (
            select(Payment)
            .options(joinedload(Payment.order), joinedload(Payment.bank_payment))
            .where(Payment.id == payment_id)
        )
        return self.session.scalars(stmt).unique().one_or_none()
