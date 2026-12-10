"""Carrier integration layer.

Each adapter declares the capabilities it really supports. No real carrier API
is configured yet (no company/credentials were supplied), so only:
  * ManualAdapter  - data entered by the sender, no external calls.
  * SimulatorAdapter - for automated tests/demo ONLY; it is not a real carrier
    and is available only when SHIPPING_SIMULATOR_ENABLED=true.
To add a real carrier: subclass CarrierAdapter, implement the documented calls,
register it in ADAPTERS, and set Carrier.integration to its key.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from decimal import Decimal

from django.conf import settings


class CarrierError(Exception):
    """The carrier could not be reached or refused the request."""


class CreateResult:
    def __init__(self, confirmed, external_reference="", tracking_number="", cost=None, estimated_arrival=None):
        self.confirmed = confirmed
        self.external_reference = external_reference
        self.tracking_number = tracking_number
        self.cost = cost
        self.estimated_arrival = estimated_arrival


class CarrierAdapter:
    key = ""
    capabilities = frozenset()  # subset of {"create", "quote", "track"}

    def supports(self, capability):
        return capability in self.capabilities

    def create_shipment(self, shipment, idempotency_key):
        raise NotImplementedError

    def track(self, shipment):
        raise NotImplementedError


class ManualAdapter(CarrierAdapter):
    key = "manual"
    capabilities = frozenset()


class SimulatorAdapter(CarrierAdapter):
    """Fake carrier used in tests. Never presented as a real connection."""

    key = "simulator"
    capabilities = frozenset({"create", "track"})
    fail_next = False  # tests can flip this to simulate an outage
    _created = {}

    def create_shipment(self, shipment, idempotency_key):
        if not settings.SHIPPING_SIMULATOR_ENABLED:
            raise CarrierError("محاكي التوصيل غير مفعّل.")
        if SimulatorAdapter.fail_next:
            raise CarrierError("تعذر الاتصال بشركة التوصيل (محاكاة).")
        # Same idempotency key => same remote shipment (no duplicates)
        if idempotency_key not in SimulatorAdapter._created:
            SimulatorAdapter._created[idempotency_key] = "SIM-" + uuid.uuid4().hex[:10].upper()
        ref = SimulatorAdapter._created[idempotency_key]
        return CreateResult(confirmed=True, external_reference=ref, tracking_number=ref)


class BlitzAdapter(CarrierAdapter):
    """Blitz delivery company (https://api.blitzlogis.de/integration/v1 for tests).

    The API key is NEVER written in code. It is read from the environment
    variable BLITZ_API_KEY (set it on the hosting service, e.g. Render).
    Optional: BLITZ_BASE_URL to switch from the test to the production API.
    """

    key = "blitz"
    capabilities = frozenset({"create"})
    DEFAULT_BASE_URL = "https://api.blitzlogis.de/integration/v1"

    def _base_url(self):
        return os.environ.get("BLITZ_BASE_URL", self.DEFAULT_BASE_URL).rstrip("/")

    def _request(self, method, path, payload=None):
        api_key = os.environ.get("BLITZ_API_KEY", "").strip()
        if not api_key:
            raise CarrierError("ربط Blitz غير مفعّل بعد (المفتاح غير مضبوط).")
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(
            self._base_url() + path,
            data=data,
            method=method,
            headers={
                "X-Api-Key": api_key,
                "Content-Type": "application/json",
                "Accept-Language": "ar",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise CarrierError("مفتاح Blitz غير صحيح أو ملغي.")
            if e.code == 400:
                try:
                    detail = json.loads(e.read().decode("utf-8")).get("errors", "")
                except Exception:
                    detail = ""
                raise CarrierError(f"Blitz رفضت البيانات: {detail}"[:240])
            raise CarrierError(f"تعذر الاتصال بشركة التوصيل (رمز {e.code}).")
        except (urllib.error.URLError, TimeoutError, ValueError):
            raise CarrierError("تعذر الاتصال بشركة التوصيل.")

    def _find_village_id(self, area, city):
        """Look the village up by name (area first, then city)."""
        for name in (area, city):
            name = (name or "").strip()
            if not name:
                continue
            result = self._request("GET", "/villages?search=" + urllib.parse.quote(name))
            villages = result.get("data") or []
            if villages:
                return villages[0]["id"]
        raise CarrierError("لم نجد منطقة التسليم عند Blitz. تحقق من المدينة/المنطقة.")

    def create_shipment(self, shipment, idempotency_key):
        order = shipment.order
        village_id = self._find_village_id(order.delivery_area, order.delivery_city)
        address_line = " - ".join(
            p.strip() for p in (order.delivery_address, order.delivery_landmark) if p and p.strip()
        ) or "-"
        payload = {
            "externalReference": idempotency_key,
            "receiverName": order.recipient_name,
            "receiverPhone": order.recipient_phone,
            "receiverAddress": {"villageId": village_id, "addressLine": address_line},
            "cod": float(getattr(order, "total", 0) or 0),
            "shipmentType": "COD",
        }
        result = self._request("POST", "/packages", payload)
        barcode = result.get("barcode")
        if not barcode:
            raise CarrierError("ردّ Blitz غير مكتمل.")
        cost = result.get("cost")
        return CreateResult(
            confirmed=True,
            external_reference=barcode,
            tracking_number=barcode,
            cost=Decimal(str(cost)) if cost is not None else None,
        )


ADAPTERS = {a.key: a for a in (ManualAdapter(), SimulatorAdapter(), BlitzAdapter())}


def get_adapter(carrier):
    if carrier is None:
        return ADAPTERS["manual"]
    adapter = ADAPTERS.get(carrier.integration)
    if adapter is None:
        raise CarrierError("لا يوجد مكوّن تكامل مُعدّ لهذه الشركة؛ استخدم الإدخال اليدوي.")
    return adapter
