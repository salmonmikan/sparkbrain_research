"""The pass lines of the plans in notes/, applied to the summaries.

python research/surprise-birth/code/judge.py --out OUT [--results DIR] [--exp 1|2|3|4|5|6]
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parents[1]
WIRINGS = ("wire_active", "wire_now", "wire_random")


def three(s: dict[str, Any]) -> dict[str, bool]:
    now = s["surprise"]
    return {
        "J1": s["surprise-never"]["new_B"][1] > 0.10 and now["new_B"][0] >= 0.75,
        "J2": now["old_B"][0] >= 0.75 and s["surprise-quiet"]["old_B"][1] >= -0.10,
        "J3": s["surprise-picked"]["new_B"][1] > 0 and s["surprise-moment"]["new_B"][1] > 0,
    }


def block(s: dict[str, Any]) -> dict[str, bool]:
    j = three(s)
    j["J4"] = all(s[f"surprise-{w}"][k][1] > 0 for w in WIRINGS for k in ("old_B", "new_B"))
    j["J6"] = j["J2"] and s["surprise-never"]["branch_B"][1] > 0
    return j


def growth(s: dict[str, Any]) -> dict[str, bool]:
    me, none = s["surprise"], s["never"]
    return {
        "J5_settles": me["alive_25to30"][0] <= 1.25 * me["alive_10to15"][0],
        "J5_below_50": me["alive_most"] < 50,
        "J5_no_runaway": me["max_hz"] <= 50,
        "J5_same_rate": abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
    }


def after(s: dict[str, Any]) -> dict[str, bool]:
    once = s["surprise-every_once"]["new_B"]
    return {
        "K1": once[1] > 0,
        "K1_not_needed": once[1] <= 0 and once[2] <= 0.10,
        "K2": s["surprise-picked_once"]["new_B"][1] > 0,
        "K3": s["twin-picked_many"]["new_B"][1] > 0,
    }


def judge1(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: block(read(b)) for b in ("a", "b")}
    grown = growth(read("long"))
    both = {j: blocks["a"][j] and blocks["b"][j] for j in blocks["a"]}
    both["J5"] = all(grown.values())
    return {
        "both_blocks": dict(sorted(both.items())),
        "yes": all(both[j] for j in ("J1", "J2", "J3", "J5")),
        "blocks": blocks,
        "growth": grown,
        "after": {b: after(read(f"after_{b}")) for b in ("a", "b")},
        "elsewhere": {
            n: three(read(n)) for n in ("wiring7", "wiring11", "wiring23", "forget1", "idle1")
        },
    }


def second(s: dict[str, Any], long: dict[str, Any]) -> dict[str, bool]:
    """Experiment 2: ``own`` stands where experiment 1 had ``surprise``."""
    named = {k.replace("own", "surprise"): v for k, v in s.items()}
    me, more, none = long["own"], long["own-never"], long["never"]
    return {
        "M1": all(three(named).values()),
        "M2": me["old"][0] >= 0.75 and more["old"][1] > 0,
        "M3": me["last"][0] >= 0.75 and more["last"][1] > 0,
        "M4": me["alive_last5"][0] <= 1.25 * me["alive_10to15"][0]
        and me["alive_ever_most"] < 50
        and me["hz_ever_most"] <= 50
        and abs(me["hz"][0] / none["hz"][0] - 1) <= 0.10,
        "M5": long["before"]["retuned-as_is"][1] > 0,
    }


def judge2(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: second(read(f"short_{b}"), read(f"long_{b}")) for b in ("a", "b")}
    both = {m: blocks["a"][m] and blocks["b"][m] for m in blocks["a"]}
    return {
        "both_blocks": both,
        "yes": all(both[m] for m in ("M1", "M2", "M3", "M4")),
        "blocks": blocks,
    }


def third(strokes: dict[str, Any], pairs: dict[str, Any], short: dict[str, Any]) -> dict[str, bool]:
    """Experiment 3: does reusing Sparks stop the growth, and at what price?"""
    me, own = strokes["reuse"], strokes["own"]
    lives = (strokes, pairs)
    return {
        "N1": me["alive_last5"][0] <= 1.05 * me["alive_middle5"][0]
        and me["births_2nd_half"][0] <= 1.0
        and me["alive_last5"][0] <= 0.5 * own["alive_last5"][0],
        "N2": strokes["reuse-never"]["carries_on"][1] > 0
        and strokes["reuse-own"]["carries_on"][1] > -0.05
        and strokes["reuse-culled"]["carries_on"][1] > 0,
        "N3": pairs["reuse"]["alive_last5"][0] <= 1.10 * pairs["reuse"]["alive_10to15"][0]
        and pairs["reuse-own"]["alive_last5"][2] < 0
        and all(
            s["reuse"]["alive_ever_most"] < 50
            and s["reuse"]["hz_ever_most"] <= 50
            and abs(s["reuse"]["hz"][0] / s["never"]["hz"][0] - 1) <= 0.10
            for s in lives
        ),
        "N4": all(
            pairs["reuse"][k][0] >= 0.75 and pairs["reuse-own"][k][1] > -0.15
            for k in ("old", "last")
        ),
        "N5": all(
            short["reuse"][k][0] >= 0.75 and short["reuse-own"][k][1] > -0.10
            for k in ("old", "new")
        )
        and short["reuse-never"]["new"][1] > 0,
    }


def judge3(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: third(*(read(f"{x}_{b}") for x in ("strokes", "pairs", "short"))) for b in "ab"}
    both = {n: blocks["a"][n] and blocks["b"][n] for n in blocks["a"]}
    return {"both_blocks": both, "yes": all(both.values()), "blocks": blocks}


def within(x: list[float], much: float) -> bool:
    return -much < x[1] and x[2] < much


def fourth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 4: is it really remembered less well, and why?"""
    d = s["reuse-own"]
    return {
        "P1": d["old"][2] < 0,
        "P2": s["reuse"]["old"][0] >= 0.75 and d["old"][1] > -0.15,
        "P3": d["answer"][2] < 0 and within(d["alone_answer"], 0.10) and d["from_leftovers"][2] < 0,
        "P4": s["one"]["answer"][2] < 0 and within(s["adopt"]["answer"], 0.10),
    }


def judge4(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: fourth(read(b)) for b in "ab"}
    return {
        "both_blocks": {p: blocks["a"][p] and blocks["b"][p] for p in blocks["a"]},
        "blocks": blocks,
    }


def fifth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 5: how long is what stopped coming remembered?"""
    q, groups = s["busy"], ("few", "many")
    return {
        "R1": all(q["held"][f"reuse-own_{g}"][1] > -0.10 for g in groups),
        "R1_shorter": any(q["held"][f"reuse-own_{g}"][2] < 0 for g in groups),
        "R2": q["minutes"]["reuse_many/reuse_few"][1] > 2,
        "R3": all(
            q["at_stop"][f"reuse_{g}"][0] >= 0.75 and q["late"][f"reuse_{g}"][2] < 0.65
            for g in groups
        ),
    }


def judge5(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: fifth(read(b)) for b in "ab"}
    return {
        "both_blocks": {r: blocks["a"][r] and blocks["b"][r] for r in blocks["a"]},
        "blocks": blocks,
    }


def sixth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 6: does what is nearly forgotten come back when it comes once more?"""
    held = [s[case]["held"] for case in ("many8", "few3")]
    return {
        "R1": all(h["reuse_back"][0] >= 0.75 and h["reuse_back-fresh"][1] > 0 for h in held),
        "R2": all(h["reuse_back-first"][1] > -0.10 for h in held),
        "R3": all(h["reuse-own_back"][1] > -0.10 for h in held),
        "R4": s["gone"]["held"]["reuse_back-fresh"][2] < 0.10,
    }


def judge6(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: sixth(read(b)) for b in "ab"}
    return {
        "both_blocks": {r: blocks["a"][r] and blocks["b"][r] for r in blocks["a"]},
        "blocks": blocks,
    }


def seventh(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 7: ten comings in a row, or with gaps between them."""
    held, cover = s["held"], s["cover"]
    apart = [held[f"reuse_{p}-row"] for p in ("short", "grow")]
    return {
        "R1": all(x[2] < 0.07 for x in apart),
        "R2": all(x[1] > -0.07 for x in apart),
        "R3": cover["reuse_grow-early"][1] > 0 and held["reuse_grow-once"][1] > 0,
        "R4": held["reuse_even-row"][2] < 0 and cover["reuse_grow-even"][1] > 0,
    }


def judge7(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: seventh(read(b)) for b in "ab"}
    return {
        "both_blocks": {r: blocks["a"][r] and blocks["b"][r] for r in blocks["a"]},
        "blocks": blocks,
    }


def eighth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 8: the longer ago, the longer it stays."""
    gain = s["gain"]
    return {
        "G1": gain["faded_grow"][1] > 0.07,
        "G2": gain["faded-today_grow"][1] > 0,
        "G3": gain["faded-flat_grow"][1] > 0,
        "G4": all(s[k]["faded-today"][1] > -0.10 for k in ("stay", "new"))
        and s["alive"]["faded/today"][2] < 1.5
        and max(v for k, v in s["max_hz"].items() if k.startswith("faded")) < 50,
    }


def judge8(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: eighth(read(b)) for b in "ab"}
    return {
        "both_blocks": {g: blocks["a"][g] and blocks["b"][g] for g in blocks["a"]},
        "blocks": blocks,
    }


def ninth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 9: a newborn's links start out harder to forget."""
    return {
        "S1": s["held"]["start-faded_even"][1] > 0.07,
        "S2": all(s[k]["start-faded"][1] > -0.10 for k in ("stay", "new"))
        and s["alive"]["start/faded"][2] < 1.5
        and max(v for k, v in s["max_hz"].items() if k.startswith("start")) < 50,
        "S3": s["alive"]["start/slower"][2] < 0.8,
    }


def judge9(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: ninth(read(b)) for b in "ab"}
    return {
        "both_blocks": {g: blocks["a"][g] and blocks["b"][g] for g in blocks["a"]},
        "blocks": blocks,
    }


def tenth(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 10: two hours, with the regulars staying the same or replaced."""
    worlds = ("same", "turn")
    return {
        "T1": s["grows"]["both_same"][2] < 1.15,
        "T2": s["ago"]["both_turn"][1] > 0.70,
        "T3": s["sparks_before"]["both_turn"][2] < 18
        and s["sparks_newcomer"]["both_turn"][2] < s["sparks_newcomer"]["both_same"][0] + 3,
        "T4": all(s["alive"][f"both/today_{w}"][2] < 1.5 for w in worlds)
        and max(v for k, v in s["max_hz"].items() if k.startswith("both")) < 50,
    }


def judge10(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: tenth(read(b)) for b in "ab"}
    return {
        "both_blocks": {g: blocks["a"][g] and blocks["b"][g] for g in blocks["a"]},
        "blocks": blocks,
    }


def eleventh(s: dict[str, Any]) -> dict[str, bool]:
    """Experiment 11: regulars replaced every five minutes for two hours."""
    name = "both_5"
    return {
        "U1": s["settles"][name][2] < 1.10,
        "U2": s["before"][name][1] > 20 and s["before"][name][2] < 36,
        "U3": s["within"][name][1] > 0.60,
        "U4": s["fades"][name][1] > 0,
        "U5": s["max_hz"][name] < 50,
    }


def judge11(read: Callable[[str], dict[str, Any]]) -> dict[str, Any]:
    blocks = {b: eleventh(read(b)) for b in "ab"}
    return {
        "both_blocks": {g: blocks["a"][g] and blocks["b"][g] for g in blocks["a"]},
        "blocks": blocks,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--out", type=Path)
    p.add_argument("--exp", type=int, choices=range(1, 12), default=1)
    a = p.parse_args()

    def read(name: str) -> dict[str, Any]:
        return json.loads((a.results / f"exp{a.exp}_{name}" / "summary.json").read_text())

    judges = (judge1, judge2, judge3, judge4, judge5, judge6, judge7, judge8, judge9, judge10)
    judges += (judge11,)
    out = judges[a.exp - 1](read)
    text = json.dumps(out, indent=1)
    print(text)
    if a.out:
        a.out.write_text(text + "\n")


if __name__ == "__main__":
    main()
