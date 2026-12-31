"""The arms differ in one thing at a time, and the lines read as in the plan."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import rest


def test_one_thing_at_a_time():
    for name in ("opens", "needs_home", "needs_fade", "needs_rest"):
        a, b = (rest.ARMS[x] for x in rest.JUDGED[name])
        assert a[0] == b[0] == 8
        assert sum(x != y for x, y in zip(a, b, strict=True)) == (2 if name == "opens" else 1)
    assert rest.ARMS["one_both"][1:] == rest.ARMS["both"][1:] == rest.ARMS["new_both"][1:]
    assert rest.ARMS["one_today"][1:] == rest.ARMS["today"][1:] == rest.ARMS["new_today"][1:]


def test_the_lines():
    up, flat, wide, down = (
        (0.2, 0.1, 0.3),
        (0.0, -0.05, 0.05),
        (0.05, -0.2, 0.3),
        (-0.2, -0.3, -0.1),
    )

    def judge(opens, home=up, fade=up, awake=up, keeps=flat, after=up):
        got = {"opens": opens, "needs_home": home, "needs_fade": fade, "needs_rest": awake}
        return rest.judge(got | {"keeps": keeps, "old_after_one_both": after})

    assert judge(up)["answer"] == "opens again, and it takes all three"
    for k in ("home", "fade", "awake"):
        assert judge(up, **{k: wide})["answer"].endswith("not all three are shown to be needed")
    assert judge(flat)["answer"] == "stays closed" and judge(wide)["answer"] == "open"
    said = [judge(up, keeps=x)["keeps"] for x in (flat, wide, down)]
    assert said == ["no loss", "undecided", "loss"]
    assert judge(up)["remembers"] and not judge(up, after=flat)["remembers"]
