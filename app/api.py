from fastapi import APIRouter, Depends, FastAPI, HTTPException, status
from sqlalchemy.orm import Session

from app.bank.client import HttpBankApiClient
from app.config import settings
from app.database import get_db
from app.exceptions import BankApiError, DomainError, NotFoundError
from app.repositories import OrderRepository
from app.schemas import ErrorResponse, OrderResponse, PaymentCreateRequest, PaymentResponse, RefundRequest
from app.services.payments import PaymentService

router = APIRouter()


def get_bank_client() -> HttpBankApiClient:
    return HttpBankApiClient(settings.bank_base_url, settings.bank_timeout_seconds)


def get_payment_service(
    db: Session = Depends(get_db),
    bank_client: HttpBankApiClient = Depends(get_bank_client),
) -> PaymentService:
    return PaymentService(session=db, bank_client=bank_client)


@router.get("/orders", response_model=list[OrderResponse])
def list_orders(db: Session = Depends(get_db)) -> list[OrderResponse]:
    orders = OrderRepository(db).list()
    return [OrderResponse.from_model(order) for order in orders]


@router.get("/orders/{order_id}", response_model=OrderResponse, responses={404: {"model": ErrorResponse}})
def get_order(order_id: int, db: Session = Depends(get_db)) -> OrderResponse:
    order = OrderRepository(db).get(order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")
    return OrderResponse.from_model(order)


@router.post(
    "/orders/{order_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
def create_payment(order_id: int, payload: PaymentCreateRequest, service: PaymentService = Depends(get_payment_service)) -> PaymentResponse:
    try:
        payment = service.create_payment(order_id, payload.method, payload.amount, payload.currency)
        return PaymentResponse.from_model(payment)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except BankApiError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except DomainError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/payments/{payment_id}/refund",
    response_model=PaymentResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
def refund_payment(payment_id: int, payload: RefundRequest, service: PaymentService = Depends(get_payment_service)) -> PaymentResponse:
    try:
        payment = service.refund_payment(payment_id, payload.amount)
        return PaymentResponse.from_model(payment)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DomainError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
    "/payments/{payment_id}/sync",
    response_model=PaymentResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 502: {"model": ErrorResponse}},
)
def sync_payment(payment_id: int, service: PaymentService = Depends(get_payment_service)) -> PaymentResponse:
    try:
        payment = service.sync_with_bank(payment_id)
        return PaymentResponse.from_model(payment)
    except NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except BankApiError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except DomainError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


def create_app() -> FastAPI:
    app = FastAPI(title="Payment Service", version="0.1.0")
    app.include_router(router)
    return app
