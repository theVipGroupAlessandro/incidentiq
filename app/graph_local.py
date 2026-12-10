"""Ricerca dei chiamanti a monte sul grafo, in puro Python (senza Neo4j).

Serve finché Neo4j non è disponibile, e dopo come "risposta attesa" per verificare le query Cypher.
"""
from collections import deque


def upstream_callers(service, services, calls, max_hops=3):
    """Restituisce i servizi che chiamano `service`, direttamente o indirettamente.

    Risultato: dizionario {servizio: distanza}, ordinato per distanza e poi per nome.
    Distanza 1 = chiamante diretto, 2 = chiamante del chiamante, e così via fino a `max_hops`.
    Il servizio di partenza non compare mai, anche se un ciclo ci riporta a lui.
    """
    if service not in services:
        raise ValueError(f"Servizio sconosciuto: {service!r}")

    # Per ogni servizio, l'elenco di chi lo chiama (le frecce lette al contrario).
    callers_of = {}
    for caller, callee in calls:
        callers_of.setdefault(callee, []).append(caller)

    # Visita in ampiezza (BFS): prima tutti i servizi a distanza 1, poi a distanza 2, ...
    # così ogni servizio riceve la distanza MINIMA, e chi è già visitato non si rivisita (gestione dei cicli).
    distances = {service: 0}
    queue = deque([service])
    while queue:
        current = queue.popleft()
        if distances[current] == max_hops:
            continue  # limite di passi raggiunto: non si va oltre
        for caller in callers_of.get(current, []):
            if caller not in distances:
                distances[caller] = distances[current] + 1
                queue.append(caller)

    del distances[service]
    return dict(sorted(distances.items(), key=lambda item: (item[1], item[0])))


def downstream_callees(service, services, calls, max_hops=3):
    """Return the services that `service` calls, directly or indirectly: where a failure may be.

    Same breadth-first search as upstream_callers, following the edges forward.
    """
    reversed_calls = [(callee, caller) for caller, callee in calls]
    return upstream_callers(service, services, reversed_calls, max_hops)


def call_path(caller, callee, services, calls, max_hops=3):
    """Shortest chain of calls from `caller` to `callee`: [caller, ..., callee], or None beyond max_hops.

    Used for propagation: a symptom on `caller` can come from a failure on `callee` only along such a chain.
    When several chains are equally short, the first one found is returned (one valid path, not all).
    """
    for service in (caller, callee):
        if service not in services:
            raise ValueError(f"Unknown service: {service!r}")
    callees_of = {}
    for source, target in calls:
        callees_of.setdefault(source, []).append(target)
    previous = {caller: None}
    queue = deque([(caller, 0)])
    while queue:
        current, hops = queue.popleft()
        if current == callee:
            path = []
            while current is not None:
                path.append(current)
                current = previous[current]
            return path[::-1]
        if hops == max_hops:
            continue
        for target in callees_of.get(current, []):
            if target not in previous:
                previous[target] = current
                queue.append((target, hops + 1))
    return None


def hops_between(a, b, services, calls, max_hops=3):
    """Shortest distance between two services ignoring the direction of the calls (proximity), or None."""
    both_ways = calls + [(callee, caller) for caller, callee in calls]
    path = call_path(a, b, services, both_ways, max_hops)
    return len(path) - 1 if path else None
