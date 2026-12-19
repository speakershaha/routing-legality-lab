"""Independent verifier for bounded, axis-aligned grid trees. No solver imports."""
from collections import defaultdict
import json
from math import prod
import re

LIMIT = 1_048_576


class Invalid(ValueError):
    """An input violates the wire format or the trusted grid contract."""


def require(ok, code):
    if not ok:
        raise Invalid(code)


def _unique(pairs):
    obj = {}
    for key, value in pairs:
        require(key not in obj, "duplicate_key")
        obj[key] = value
    return obj


def load(raw):
    require(len(raw) <= LIMIT, "input_too_large")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)


def triple(value):
    return (type(value) is list and len(value) == 3
            and all(type(x) is int for x in value))


def point(value, size):
    require(triple(value), "bad_coordinate")
    require(all(0 <= x < n for x, n in zip(value, size)), "out_of_bounds")
    return tuple(value)


def validate_grid(grid):
    require(type(grid) is dict and grid.keys() == {"size", "nets"}, "bad_grid")
    size, nets = grid["size"], grid["nets"]
    require(triple(size) and min(size) >= 1 and prod(size) <= 4096, "bad_size")
    require(type(nets) is dict and 1 <= len(nets) <= 64, "bad_nets")
    pins = set()
    for name, terminals in nets.items():
        require(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,31}", name), "bad_name")
        require(type(terminals) is list and 2 <= len(terminals) <= 16, "bad_terminals")
        for terminal in terminals:
            p = point(terminal, size)
            require(p not in pins, "pin_collision")
            pins.add(p)


def inspect(grid, proposal):
    """Compute coverage, tree structure and usage from edges, never from a score."""
    validate_grid(grid)
    require(type(proposal) is dict and set(proposal) == {"routes", "excess"}, "bad_proposal")
    claim = proposal["excess"]
    require(type(claim) is int and claim >= 0, "bad_claim")
    routes = proposal["routes"]
    require(type(routes) is dict and routes.keys() == grid["nets"].keys(), "net_coverage")
    vertices = defaultdict(set)
    segments = defaultdict(set)
    issues = set()
    xy = vias = 0
    for name, pins in grid["nets"].items():
        edges = routes[name]
        require(type(edges) is list, "bad_edges")
        graph = {tuple(p): set() for p in pins}
        for edge in edges:
            require(type(edge) is list and len(edge) == 2, "bad_edge")
            u, v = (point(p, grid["size"]) for p in edge)
            require(sum(abs(a - b) for a, b in zip(u, v)) == 1, "non_unit_step")
            require(v not in graph.setdefault(u, set()), "duplicate_edge")
            graph[u].add(v)
            graph.setdefault(v, set()).add(u)
            segments[tuple(sorted((u, v)))].add(name)
            if u[2] == v[2]:
                xy += 1
            else:
                vias += 1
        # Pins are mandatory vertices, even when no submitted edge mentions them.
        pending = [tuple(pins[0])]
        reached = set(pending)
        while pending:
            for nxt in graph[pending.pop()]:
                if nxt not in reached:
                    reached.add(nxt)
                    pending.append(nxt)
        if len(reached) != len(graph):
            issues.add("disconnected")
        elif len(edges) != len(graph) - 1:
            issues.add("cycle")
        for u in graph:
            vertices[u].add(name)

    conflicts = sorted(v for v, users in vertices.items() if len(users) > 1)
    excess = sum(len(users) - 1 for users in vertices.values())
    shared = sum(len(users) > 1 for users in segments.values())
    if conflicts:
        issues.add("vertex_conflict")
    if shared:
        issues.add("edge_conflict")
    if claim:
        issues.add("reported_excess")
    if claim != excess:
        issues.add("claim_mismatch")
    return dict(accepted=not issues, issues=sorted(issues), claimed=claim,
                excess=excess, first_conflict=list(conflicts[0]) if conflicts else None,
                shared_edges=shared, xy=xy, vias=vias)

