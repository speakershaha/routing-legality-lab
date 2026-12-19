"""Test producer. A completed search may still have shared vertices.

This program is an internal child process. Its stdout is unverified input
to gate.py. It does not import or call the verifier.
"""
from collections import deque
import json
import sys


def attach(pin, tree, blocked, size):
    queue = deque([pin])
    parent = {pin: None}
    while queue:
        u = queue.popleft()
        if u in tree:
            path = [u]
            while parent[path[-1]] is not None:
                path.append(parent[path[-1]])
            return path
        for axis in range(3):
            for step in (-1, 1):
                pos = u[axis] + step
                if 0 <= pos < size[axis]:
                    v = u[:axis] + (pos,) + u[axis + 1:]
                    if v not in blocked and v not in parent:
                        parent[v] = u
                        queue.append(v)
    return None


def propose(grid):
    nets = {k: list(map(tuple, v)) for k, v in grid["nets"].items()}
    all_pins = {p for pins in nets.values() for p in pins}
    used = set()
    routes = {}
    extra = 0
    for name in sorted(nets):
        pins = nets[name]
        reserved = all_pins.difference(pins)
        tree = {pins[0]}
        edges = []
        for goal in pins[1:]:
            path = attach(goal, tree, used | reserved, grid["size"])
            if path is None:
                # Deliberate counterexample: retry without other routes.
                # A zero process exit means a candidate was produced.
                path = attach(goal, tree, reserved, grid["size"])
            if path is None:
                return None
            edges.extend(zip(path, path[1:]))
            tree.update(path)
        extra += len(used & tree)
        used.update(tree)
        routes[name] = edges
    return {"excess": extra, "routes": routes}


if __name__ == "__main__":
    candidate = propose(json.load(sys.stdin))
    if candidate is None:
        sys.exit(1)
    print(json.dumps(candidate, separators=(",", ":")))

