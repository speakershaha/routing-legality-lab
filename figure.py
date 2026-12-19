"""Render the two measured CLI outcomes as deterministic, standalone SVG."""
import argparse
from html import escape
import json
from pathlib import Path
import subprocess
import sys

from gate import run_producer
from legality import inspect, load

BASE = Path(__file__).resolve().parent
OUT = BASE / "crossing.svg"
INK, MUTED = "#142d44", "#435e74"
EW, NS, RED, GREEN = "#2260bc", "#7b42bc", "#b53b23", "#006e56"


def measure(n):
    src = BASE / "examples" / f"cross-{n}.json"
    grid = load(src.read_bytes())
    raw = run_producer(grid)
    raw.check_returncode()
    proposal = load(raw.stdout)
    cli = subprocess.run([sys.executable, "-B", str(BASE / "gate.py"), str(src)],
                         capture_output=True, timeout=20)
    diag = json.loads(cli.stderr)
    if diag != dict(producer_exit=raw.returncode, **inspect(grid, proposal)):
        raise RuntimeError("producer and CLI disagree")
    if diag["accepted"]:
        if cli.returncode or json.loads(cli.stdout) != {"grid": grid, "routes": proposal["routes"]}:
            raise RuntimeError("delivery did not match the proposal")
    elif cli.returncode != 2 or cli.stdout:
        raise RuntimeError("rejected proposal reached stdout")
    return grid, proposal["routes"], diag, cli.returncode, len(cli.stdout)


def figure():
    items = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="504" '
             'viewBox="0 0 1040 504" role="img" aria-labelledby="title desc">',
             '<title id="title">The same crossing on one and two layers</title>',
             '<desc id="desc">Both producer processes finish successfully. The gate rejects '
             'the shared center and accepts a separate layer joined by two vias.</desc>',
             '<rect width="1040" height="504" rx="18" fill="#edf3f8"/>']

    def label(x, y, text, size=18, fill=INK, weight=500, anchor="start"):
        items.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{fill}" '
                     f'font-family="Arial, Helvetica, sans-serif" font-size="{size}" '
                     f'font-weight="{weight}">{escape(str(text))}</text>')

    def line(a, b, color, width):
        items.append(f'<path d="M{a[0]} {a[1]} L{b[0]} {b[1]}" stroke="{color}" '
                     f'stroke-width="{width}" stroke-linecap="round"/>')

    def dot(a, r, fill, stroke="none", width=0):
        items.append(f'<circle cx="{a[0]}" cy="{a[1]}" r="{r}" fill="{fill}" '
                     f'stroke="{stroke}" stroke-width="{width}"/>')

    label(32, 43, "One crossing, two delivery decisions", 28, weight=700)
    for x, color, text in [(698, EW, "East–west"), (856, NS, "North–south")]:
        line((x, 34), (x+22, 34), color, 6)
        label(x+33, 40, text, 17)

    for n, left in [(1, 20), (2, 530)]:
        grid, routes, diag, status, count = measure(n)
        accepted = diag["accepted"]
        if accepted != (n == 2):
            raise RuntimeError("unexpected control outcome")
        accent = GREEN if accepted else RED
        cx = left + 245
        items.append(f'<rect x="{left}" y="66" width="490" height="418" rx="14" fill="white"/>')
        label(left + 22, 101, "Two layers" if n == 2 else "One layer", 23, weight=700)
        label(left + 468, 100, "ACCEPT" if accepted else "REJECT", 17, accent, 700, "end")
        label(left + 22, 128, f'Producer exit {diag["producer_exit"]}    /    Gate exit {status}', 17, MUTED)

        def project(p):
            x, y, z = p
            # Offset the stacked planes so vias do not visually touch other pins.
            shift = 25 * (2*z-1) if n == 2 else 0
            return cx + (x-y)*76 + shift, (322 if n == 2 else 264) + (x+y-2)*34 - 110*z

        vias = [(u, v) for edges in routes.values() for u, v in edges if u[2] != v[2]]
        for z in range(grid["size"][2]):
            corners = [project((x,y,z)) for x,y in [(0,0),(2,0),(2,2),(0,2)]]
            pts = " ".join(f"{x},{y}" for x,y in corners)
            items.append(f'<polygon points="{pts}" fill="#e2edf6" fill-opacity="0.46"/>')
            for i in range(3):
                line(project((i,0,z)), project((i,2,z)), "#adc3d6", 2)
                line(project((0,i,z)), project((2,i,z)), "#adc3d6", 2)
                for j in range(3):
                    dot(project((i,j,z)), 4, "#7996ae")
            label(left+24, project((1,1,z))[1]+6, f"Z{z}", 16, MUTED, 700)
            for net, edges in routes.items():
                for u, v in edges:
                    if u[2] == v[2] == z:
                        line(project(u), project(v), EW if net == "EW" else NS, 8)
        for u, v in vias:
            line(project(u), project(v), "white", 10)
            line(project(u), project(v), NS, 5)
            for p in (u, v):
                dot(project(p), 8, "white", NS, 4)
        for net, pins in grid["nets"].items():
            for p in pins:
                dot(project(p), 9, EW if net == "EW" else NS, "white", 2)
        if diag["first_conflict"] is not None:
            x, y = project(diag["first_conflict"])
            dot((x,y), 18, RED, "white", 3)
            for dy in [-7, 7]:
                line((x-7, y-dy), (x+7, y+dy), "white", 3)
        line((left+22, 406), (left+468, 406), "#d2dee8", 1)
        note = f'{diag["vias"]} vias' if accepted else f'Shared vertex {tuple(diag["first_conflict"])}'
        label(left+22, 437, note, 20, accent, 700)
        label(left+22, 464, f'Excess {diag["excess"]}    /    {count} bytes on stdout', 17, MUTED)
    items.append("</svg>")
    return ("\n".join(items) + "\n").encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    svg = figure()
    if args.check:
        if OUT.read_bytes() != svg:
            raise SystemExit("SVG differs from live results")
        print("SVG matches live CLI results")
    else:
        OUT.write_bytes(svg)

