import pytest

from app.graph_local import upstream_callers
from data.topology import CALLS, SERVICES


def callers(service, max_hops=3):
    return upstream_callers(service, SERVICES, CALLS, max_hops)


def test_payment_fino_a_3_passi():
    assert callers("payment") == {"order": 1, "gateway": 2, "notification": 2, "inventory": 3}


def test_limite_di_passi():
    assert callers("payment", max_hops=2) == {"order": 1, "gateway": 2, "notification": 2}


def test_ciclo_non_include_il_servizio_di_partenza():
    # order -> notification -> order è un ciclo: order non deve comparire tra i propri chiamanti
    assert "order" not in callers("order")


def test_gateway_non_ha_chiamanti():
    assert callers("gateway") == {}


def test_servizio_sconosciuto():
    with pytest.raises(ValueError):
        callers("shipping")


def test_payment_downstream_is_notification_then_order():
    from app.graph_local import downstream_callees
    # payment calls notification; notification calls order; order calls inventory (and payment, the start).
    assert downstream_callees("payment", SERVICES, CALLS) == {"notification": 1, "order": 2, "inventory": 3}


def test_gateway_reaches_everything_downstream():
    from app.graph_local import downstream_callees
    assert set(downstream_callees("gateway", SERVICES, CALLS)) == {"order", "inventory", "payment", "notification"}


def test_call_path_follows_the_calls_to_the_failure():
    from app.graph_local import call_path
    assert call_path("gateway", "payment", SERVICES, CALLS) == ["gateway", "order", "payment"]
    assert call_path("payment", "payment", SERVICES, CALLS) == ["payment"]
    assert call_path("payment", "gateway", SERVICES, CALLS) is None   # nobody calls gateway
    assert call_path("inventory", "payment", SERVICES, CALLS, max_hops=2) is None   # needs 3 calls


def test_hops_between_ignores_the_direction():
    from app.graph_local import hops_between
    assert hops_between("notification", "payment", SERVICES, CALLS) == 1   # payment calls notification
    assert hops_between("gateway", "payment", SERVICES, CALLS) == 2
    assert hops_between("payment", "payment", SERVICES, CALLS) == 0
    with pytest.raises(ValueError):
        hops_between("shipping", "payment", SERVICES, CALLS)
