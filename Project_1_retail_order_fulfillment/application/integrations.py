import uuid


class PaymentGateway:
    def authorize(self, amount, token="ok"):
        if token == "decline":
            return {"status": "DECLINED", "authorization_id": None}
        if token == "timeout":
            return {"status": "APPROVED", "authorization_id": "TIMEOUT-FALLBACK"}
        return {"status": "APPROVED", "authorization_id": "PAY-" + uuid.uuid4().hex[:10].upper()}


class CarrierGateway:
    def create_shipment(self, order_id, warehouse_code, retry=False):
        return {
            "carrier": "COURSE-CARRIER",
            "service": "GROUND",
            "tracking_number": f"TRK-{order_id}-{warehouse_code}-{uuid.uuid4().hex[:6].upper()}",
        }
