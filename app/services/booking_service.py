"""Mock Carrier / TMS Booking Adapter enforcing Mandatory Human-in-the-Loop Gate."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status

from app.models.schemas import BookingResponse, QuoteResponse, QuoteStatus
from app.observability.telemetry import telemetry


class MockBookingService:
    """Adapter for downstream TMS / Carrier Booking execution."""

    BOOKABLE_STATUSES = {QuoteStatus.APPROVED, QuoteStatus.OVERRIDDEN}

    def book_approved_quote(self, quote: QuoteResponse, service_level: str = "STANDARD") -> BookingResponse:
        if quote.status == QuoteStatus.BOOKED and quote.booking_reference:
            return BookingResponse(
                booking_id=quote.booking_reference,
                quote_id=quote.quote_id,
                shipment_id=quote.shipment_id,
                carrier_code="TTLH-PARCEL-US",
                service_level=service_level,
                booked_amount=quote.total_amount or 0.0,
                currency=quote.currency,
                booking_status="CONFIRMED",
                booked_at=quote.updated_at,
                confirmation_message=f"Shipment {quote.shipment_id} is already booked under reference {quote.booking_reference}.",
            )

        if quote.status not in self.BOOKABLE_STATUSES:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Governance Policy Violation: Quote '{quote.quote_id}' has status '{quote.status.value}'. "
                    "Mandatory Human-in-the-Loop approval (APPROVED or OVERRIDDEN) is required before booking."
                ),
            )

        if quote.total_amount is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot submit quote without an authoritative calculated total_amount.",
            )

        booking_id = f"BKG-{uuid.uuid4().hex[:8].upper()}"
        booked_at = datetime.now(timezone.utc).isoformat()
        telemetry.increment("mock_booking_count")

        return BookingResponse(
            booking_id=booking_id,
            quote_id=quote.quote_id,
            shipment_id=quote.shipment_id,
            carrier_code="TTLH-PARCEL-US",
            service_level=service_level,
            booked_amount=quote.total_amount,
            currency=quote.currency,
            booking_status="CONFIRMED",
            booked_at=booked_at,
            confirmation_message=(
                f"Mock TMS Booking Confirmed: {booking_id} for Shipment {quote.shipment_id} "
                f"at ${quote.total_amount:.2f} {quote.currency} (Approved by {quote.approved_by})."
            ),
        )


booking_service = MockBookingService()
