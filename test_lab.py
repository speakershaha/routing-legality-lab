"""Black-box delivery tests and small independent graph oracles."""
import copy
from itertools import combinations, product
import json
from pathlib import Path
import subprocess
import sys
import unittest

from legality import Invalid, inspect, load, validate_grid

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"


def example(name):
    return json.loads((EXAMPLES / (name + ".json")).read_bytes())


def invoke(grid, proposal=None):
    cmd = [sys.executable, "-B", str(ROOT / "gate.py"), str(EXAMPLES / (grid + ".json"))]
    if proposal:
        cmd.extend(["--candidate", str(EXAMPLES / (proposal + ".json"))])
    return subprocess.run(cmd, capture_output=True, timeout=20)


def enumerate_paths(start, end):
    """All simple planar paths on a 3x3 grid, without using either implementation."""
    paths = []

    def walk(pos, seen):
        if pos == end:
            paths.append(seen)
            return
        x, y = pos
        for nxt in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
            if nxt not in seen and all(0 <= k < 3 for k in nxt):
                walk(nxt, seen | {nxt})

    walk(start, {start})
    return paths


def forest_oracle(edges, pins):
    """A second implementation: merge disjoint sets, reject cycles and islands."""
    groups = [{tuple(p)} for p in pins]
    for pair in edges:
        u, v = map(tuple, pair)
        touched = [g for g in groups if u in g or v in g]
        if any({u, v} <= g for g in touched):
            return False
        for g in touched:
            groups.remove(g)
        groups.append({u, v}.union(*touched))
    return len(groups) == 1


class DeliveryTests(unittest.TestCase):
    def rejected(self, grid, proposal, status):
        p = invoke(grid, proposal)
        self.assertEqual(p.returncode, status, p.stderr)
        self.assertEqual(p.stdout, b"")
        info = json.loads(p.stderr)
        self.assertFalse(info["accepted"])
        return info

    def test_crossing_is_impossible_even_with_detours(self):
        ew = enumerate_paths((0, 1), (2, 1))
        ns = enumerate_paths((1, 0), (1, 2))
        self.assertGreater(len(ew), 1)
        self.assertEqual(len(ew), len(ns))
        self.assertFalse(any(a.isdisjoint(b) for a, b in product(ew, ns)))

    def test_exit_zero_with_a_short(self):
        info = self.rejected("cross-1", None, 2)
        self.assertEqual(info["producer_exit"], 0)
        self.assertEqual(info["first_conflict"], [1, 1, 0])
        self.assertEqual((info["excess"], info["shared_edges"]), (1, 0))

    def test_two_layers(self):
        p = invoke("cross-2")
        self.assertEqual(p.returncode, 0, p.stderr)
        info = json.loads(p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual(out["grid"], example("cross-2"))
        self.assertEqual((info["xy"], info["vias"], info["excess"]), (4, 2, 0))
        used = set()
        for name, pins in out["grid"]["nets"].items():
            edges = out["routes"][name]
            self.assertTrue(forest_oracle(edges, pins))
            nodes = {tuple(p) for e in edges for p in e}
            self.assertTrue(used.isdisjoint(nodes))
            used.update(nodes)

    def test_zero_claim_conceals_a_short(self):
        info = self.rejected("cross-1", "forged", 2)
        self.assertEqual(info["claimed"], 0)
        self.assertEqual(info["issues"], ["claim_mismatch", "vertex_conflict"])

    def test_zero_actual_excess_with_a_cut(self):
        info = self.rejected("cross-2", "cut", 2)
        self.assertEqual(info["excess"], 0)
        self.assertEqual(info["issues"], ["disconnected"])

    def test_input_shape_error(self):
        self.assertEqual(self.rejected("cross-1", "cross-2", 3)["error"], "bad_proposal")

    def test_no_candidate(self):
        self.assertEqual(self.rejected("blocked", None, 4)["producer_exit"], 1)


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.grid = example("cross-2")
        self.good = example("cut")
        self.good["routes"]["NS"].append([[1, 1, 1], [1, 2, 1]])
        self.assertTrue(inspect(self.grid, self.good)["accepted"])

    def test_4096_cube_subgraphs_against_disjoint_sets(self):
        points = list(product(range(2), repeat=3))
        edges = [[list(u), list(v)] for u, v in combinations(points, 2)
                 if sum(x != y for x, y in zip(u, v)) == 1]
        pins = [[0, 0, 0], [1, 1, 1]]
        grid = {"size": [2, 2, 2], "nets": {"A": pins}}
        self.assertEqual(len(edges), 12)
        accepted = 0
        for mask in range(1 << len(edges)):
            chosen = [edge for i, edge in enumerate(edges) if mask & (1 << i)]
            result = inspect(grid, {"routes": {"A": chosen}, "excess": 0})
            self.assertEqual(result["accepted"], forest_oracle(chosen, pins), mask)
            accepted += int(result["accepted"])
        self.assertGreater(accepted, 0)
        self.assertLess(accepted, 4096)

    def test_multi_terminal_tree_and_cycle(self):
        grid = {"size": [2, 2, 1], "nets": {"tree": [[0,0,0], [1,0,0], [0,1,0]]}}
        p = {"excess": 0, "routes": {"tree": [
            [[0,0,0], [1,0,0]], [[0,0,0], [0,1,0]], [[0,1,0], [1,1,0]]]}}
        self.assertTrue(inspect(grid, p)["accepted"])
        p["routes"]["tree"].append([[1,0,0], [1,1,0]])
        self.assertEqual(inspect(grid, p)["issues"], ["cycle"])

    def test_separate_island_and_missing_terminal(self):
        self.good["routes"]["EW"].append([[0,0,1], [0,1,1]])
        self.assertIn("disconnected", inspect(self.grid, self.good)["issues"])
        self.good["routes"]["EW"] = []
        self.assertIn("disconnected", inspect(self.grid, self.good)["issues"])

    def test_shared_edge_and_foreign_pin(self):
        self.good["routes"]["NS"].extend([[[1,0,0], [1,1,0]], [[1,1,0], [2,1,0]]])
        info = inspect(self.grid, self.good)
        self.assertEqual((info["excess"], info["shared_edges"]), (2, 1))
        self.assertIn("edge_conflict", info["issues"])

    def test_claim_does_not_override_geometry(self):
        self.good["excess"] = 1
        result = inspect(self.grid, self.good)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["excess"], 0)

    def test_strict_types_and_bounds(self):
        for bad in (True, 1.0, -1, 3, "1"):
            with self.subTest(bad=bad), self.assertRaises(Invalid):
                p = copy.deepcopy(self.good)
                p["routes"]["EW"][0][0][0] = bad
                inspect(self.grid, p)
        for bad in (False, 0.0, -1, "0"):
            self.good["excess"] = bad
            with self.assertRaises(Invalid):
                inspect(self.grid, self.good)

    def test_net_coverage_and_duplicate_keys(self):
        del self.good["routes"]["EW"]
        with self.assertRaisesRegex(Invalid, "net_coverage"):
            inspect(self.grid, self.good)
        with self.assertRaisesRegex(Invalid, "duplicate_key"):
            load(b'{"routes":{"X":[],"X":[]}}')

    def test_reverse_duplicate_and_illegal_moves(self):
        for edge in ([[1,1,0],[0,1,0]], [[0,1,0],[2,1,0]],
                     [[0,1,0],[1,2,0]], [[0,1,0],[0,1,0]]):
            with self.subTest(edge=edge), self.assertRaises(Invalid):
                p = copy.deepcopy(self.good)
                p["routes"]["EW"].append(edge)
                inspect(self.grid, p)

    def test_pin_collision_and_size_cap(self):
        self.grid["nets"]["EW"][0] = [1, 0, 0]
        with self.assertRaisesRegex(Invalid, "pin_collision"):
            validate_grid(self.grid)
        self.grid["size"] = [5000, 1, 1]
        with self.assertRaisesRegex(Invalid, "bad_size"):
            validate_grid(self.grid)


if __name__ == "__main__":
    unittest.main()

