# Routing Legality Lab

A router exits **0** after connecting both nets. The routes share a single vertex, so handing them off would create a short. This small Python lab checks the actual wiring before any route reaches stdout.

[中文快速上手](QUICKSTART.zh-CN.md) · [Verifier](legality.py) · [Tests](test_lab.py)

![One-layer crossing rejected at the center, two-layer bridge accepted with two vias](crossing.svg)

## Run it offline

Use Python 3.12 with the standard library. Run from this directory. On systems where Python is named `python3`, substitute that command. No install, network, hardware or random seed is needed.

```sh
python -B gate.py examples/cross-2.json
python -B -m unittest -v
python -B figure.py --check
```

The first command emits a checked JSON document. The test suite checks that every negative example emits **zero route bytes**. The last command repeats both crossings and compares the SVG with the saved figure. To regenerate it, run `python -B figure.py`.

## Break the route

Run these separately. Each command intentionally returns a nonzero status. The JSON diagnostic goes to stderr.

```sh
python -B gate.py examples/cross-1.json
python -B gate.py examples/cross-1.json --candidate examples/forged.json
python -B gate.py examples/cross-2.json --candidate examples/cut.json
python -B gate.py examples/blocked.json
```

| Input | Gate exit | Route bytes | What the verifier sees |
|---|---:|---:|---|
| Two layers | 0 | 214 | Four in-plane edges and two vias |
| One layer | 2 | 0 | Vertex (1, 1, 0) is shared even though no edge is shared |
| Forged report | 2 | 0 | The proposal claims zero excess. The edge lists give one |
| Cut bridge | 2 | 0 | Actual excess is zero. One missing segment separates the pins |
| Blocked pins | 4 | 0 | The producer cannot construct a proposal |

**Why a detour cannot fix the first crossing.** On this particular 3×3 plane there are nine simple paths between each pair of opposing terminals. An independent enumeration checks all 81 pairs. Every pair intersects. Any connected route contains a simple terminal-to-terminal path, so adding branches cannot remove the conflict. On two layers, the north–south net can cross above the east–west net.

## Hand off a route

`gate.py GRID [--candidate PROPOSAL]` is the delivery interface. Without a proposal it captures a separate toy producer's output. The producer uses breadth-first search, sorts net names, follows the specified pin order and retries blocked connections without respecting existing routes. This deliberate fallback makes an invalid result reproducible. [_solver.py](_solver.py) is an internal test fixture. Its stdout is unchecked.

Use a trusted grid supplied separately from the proposed edges. The proposal cannot override terminals or dimensions. Capture the whole result and check the gate exit status before consuming it.

```python
import json
import subprocess
import sys

p = subprocess.run(
    [sys.executable, "-B", "gate.py", "examples/cross-2.json"],
    check=True, capture_output=True, timeout=20,
)
verified = json.loads(p.stdout)
print(verified["routes"]["NS"])
```

| Status | Meaning |
|---:|---|
| 0 | Accepted. Stdout contains one JSON object with `grid` and verified `routes` |
| 2 | Rejected geometry or excess report. Argument parsing also uses 2 for usage errors |
| 3 | Invalid file, grid, coordinate, step, net set or proposal format |
| 4 | Producer, timeout or I/O failure |

A failed validation never writes a route. Discard any output on process failure, including an interrupted write. Keep stderr separate from the payload.

### Input contract

- Both documents use UTF-8 JSON, at most 1 MiB each. Duplicate keys, extra fields, booleans in numeric fields and floating-point coordinates are rejected.
- [Grid](examples/cross-2.json) has `size` equal to three positive dimensions and `nets` mapping names to ordered terminal lists. Use 1–64 nets and 2–16 globally distinct terminals per net. The grid has at most 4,096 vertices. Names start with an ASCII letter and contain up to 32 letters, digits or underscores.
- [Proposal](examples/forged.json) has a nonnegative integer `excess` and a `routes` map with exactly the same names. Each value is an array of undirected edges `[[x,y,z],[x,y,z]]`. Each coordinate is a zero-based integer. Each edge moves one step on exactly one axis. A Z step is a via.
- Every net must form one connected, acyclic tree spanning its pins. Unused dangling branches on the same tree are allowed. Extra disconnected fragments, duplicate edges, shared vertices and shared edges fail. A net can reuse its own branch points.
- The verifier adds required terminals to each graph before traversal. It checks connectivity, counts unique edges against vertices and rebuilds per-net resource ownership. At each occupied vertex it sums demand beyond one distinct net. The reported and recomputed totals must both be zero.

### Independent checks and limits

The tests compare traversal against a disjoint-set oracle for all 4,096 edge subsets of the 2×2×2 cube with two fixed opposite pins. This covers that finite family only. Multiple-terminal trees, duplicate edges, cross-net collisions and malformed files have separate tests. The figure is generated from live CLI results and the corresponding candidate geometry.

This is a synthetic, unit-capacity graph model. It does not check spacing, process rules or electrical timing. Results do not imply performance on real designs or a competition ranking. A failed greedy search alone does not prove infeasibility.

AI generated the code, examples, tests, figure and documentation and ran them locally on CPU. Independently reviewed and verified by the project author. No hardware was measured and no data were collected from devices. No third-party benchmark, checker, netlist or solution is bundled. No redistribution license has been selected for this project.

