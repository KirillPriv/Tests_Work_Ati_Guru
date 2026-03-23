from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import httpx

from app.exceptions import BankApiError


@dataclass(slots=True)
class BankStartResponse:
    external_payment_id: str


@dataclass(slots=True)
class BankCheckResponse:
    external_payment_id: str
    amount: Decimal
    status: str
    paid_at: datetime | None
    raw_payload: str


class BankApiClient:
    def start_payment(self, order_number: str, amount: Decimal) -> BankStartResponse:
        raise NotImplementedError

    def check_payment(self, external_payment_id: str) -> BankCheckResponse:
        raise NotImplementedError


class HttpBankApiClient(BankApiClient):
    def __init__(self, base_url: str, timeout_seconds: float = 5.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout_seconds

    def start_payment(self, order_number: str, amount: Decimal) -> BankStartResponse:
        payload = {"order_number": order_number, "amount": str(amount)}
        try:
            response = httpx.post(
                f"{self.base_url}/acquiring_start",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise BankApiError("Bank API timeout during payment creation.") from exc
        except httpx.HTTPError as exc:
            raise BankApiError("Bank API HTTP error during payment creation.") from exc
        except ValueError as exc:
            raise BankApiError("Bank API returned invalid JSON during payment creation.") from exc

        external_payment_id = data.get("payment_id")
        error_message = data.get("error")
        if error_message:
            raise BankApiError(f"Bank API rejected payment creation: {error_message}")
        if not external_payment_id:
            raise BankApiError("Bank API did not return payment_id.")

        return BankStartResponse(external_payment_id=str(external_payment_id))

    def check_payment(self, external_payment_id: str) -> BankCheckResponse:
        payload = {"payment_id": external_payment_id}
        try:
            response = httpx.post(
                f"{self.base_url}/acquiring_check",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException as exc:
            raise BankApiError("Bank API timeout during payment check.") from exc
        except httpx.HTTPError as exc:
            raise BankApiError("Bank API HTTP error during payment check.") from exc
        except ValueError as exc:
            raise BankApiError("Bank API returned invalid JSON during payment check.") from exc

        if data.get("error"):
            raise BankApiError(f"Bank API payment check failed: {data['error']}")

        try:
            paid_at = datetime.fromisoformat(data["paid_at"]) if data.get("paid_at") else None
            amount = Decimal(str(data["amount"]))
        except (KeyError, ValueError) as exc:
            raise BankApiError("Bank API returned malformed payment data.") from exc

        return BankCheckResponse(
            external_payment_id=str(data["payment_id"]),
            amount=amount,
            status=str(data["status"]),
            paid_at=paid_at,
            raw_payload=json.dumps(data, ensure_ascii=True),
        )
