"""Tournament team selection, phase ratings and bowling rotations."""

from collections import Counter
from statistics import mean

PHASES = ("pp", "mid", "death")


def phase(over):
    return 0 if over < 6 else 1 if over < 15 else 2


def profile(rp):
    p = rp.player
    s = p.sim_stats or {}
    role = p.role
    overall = p.ovr or 65
    ability = s.get("ability", overall)
    ceiling = s.get("potential", overall)

    def skill(kind):
        primary = role == "AR" or (role == "BOWL") == (kind == "bowl")
        base = s.get(kind + "_ovr", s.get(kind, overall if primary else 32))
        form = s.get(kind + "_form", base)
        peak = min(99, base + (ceiling - ability if primary else 0))
        return [
            round(
                0.4 * base
                + 0.25 * form
                + 0.2 * s.get(kind + "_" + k, base)
                + 0.1 * peak
                + 0.05 * base,
                2,
            )
            for k in PHASES
        ]

    bat, bowl = skill("bat"), skill("bowl")
    traits = []
    if max(bat) >= 80:
        traits.append(
            ["Powerplay hitter", "Middle overs", "Finisher"][bat.index(max(bat))]
        )
    if role in ("AR", "BOWL") and max(bowl) >= 75:
        traits.append(
            ["New ball", "Middle-overs bowler", "Death bowler"][bowl.index(max(bowl))]
        )
    if ceiling - ability >= 7:
        traits.append("High upside")
    return dict(
        id=rp.id,
        name=p.name,
        role=role,
        os=p.is_overseas,
        bat=bat,
        bowl=bowl,
        eligible=role in ("AR", "BOWL") and max(bowl) >= 50,
        style=s.get("style", "neutral"),
        field=s.get("fielding", 72),
        potential=ceiling,
        ability=ability,
        form=s.get("form", ability),
        games=s.get("form_games", 0),
        last=s.get("last_seen"),
        traits=traits,
        uncapped=rp.set_name.lower().startswith("uncapped"),
        price=rp.sold_price or 1,
    )


def valid_xi(xi):
    if len(xi) != 11 or len({p["id"] for p in xi}) != 11:
        raise ValueError("Pick 11 different players")
    if sum(p["os"] for p in xi) > 4:
        raise ValueError("Pick at most four overseas players")
    if not any(p["role"] == "WK" for p in xi):
        raise ValueError("Pick a wicketkeeper")
    if sum(p["eligible"] for p in xi) < 5:
        raise ValueError("Pick at least five eligible bowlers")


def rotation(xi, plan=None):
    pool = {p["id"]: p for p in xi if p["eligible"]}
    if plan:
        if (
            len(plan) != 20
            or not set(plan) <= pool.keys()
            or max(Counter(plan).values()) > 4
            or any(a == b for a, b in zip(plan, plan[1:]))
        ):
            raise ValueError(
                "Assign 20 overs to eligible bowlers, at most four each and none consecutive"
            )
        return list(plan)
    # Reserve late overs first. Only take an option if enough slots remain
    # to finish without ever requiring consecutive overs from one bowler.
    left = dict.fromkeys(pool, 4)
    reverse = []
    for over in reversed(range(20)):
        candidates = []
        for key, p in pool.items():
            if left[key] == 0 or reverse and key == reverse[-1]:
                continue
            capacity = sum(
                min(n - (key == k), (over + (key != k)) // 2) for k, n in left.items()
            )
            if capacity >= over:
                candidates.append(key)
        pick = max(candidates, key=lambda k: pool[k]["bowl"][phase(over)])
        reverse.append(pick)
        left[pick] -= 1
    return reverse[::-1]


def prepare(squad, ids, options):
    players = {p["id"]: p for p in squad}
    if not set(ids) <= players.keys():
        raise ValueError("Pick only your own players")
    xi = [players[i] for i in ids]
    valid_xi(xi)
    captain = options.get("captain") or ids[0]
    keeper = options.get("keeper") or next(p["id"] for p in xi if p["role"] == "WK")
    if captain not in ids or keeper not in ids or players[keeper]["role"] != "WK":
        raise ValueError("Select a captain and a wicketkeeper from your XI")
    # Optional batting specialist to bowling specialist swap, reversed when chasing.
    field = list(xi)
    sub, out = options.get("impact"), options.get("replace")
    if sub is not None or out is not None:
        if (
            sub not in players
            or sub in ids
            or out not in ids
            or out in (captain, keeper)
            or (players[sub]["os"] and sum(p["os"] for p in xi) == 4)
        ):
            raise ValueError(
                "Select a legal bench substitute and replace someone other than captain or keeper"
            )
        field[ids.index(out)] = players[sub]
        valid_xi(field)
    order = rotation(field, options.get("overs"))
    return dict(
        xi=xi,
        field=field,
        overs=order,
        keeper=keeper,
        captain=captain,
        batting=options.get("batting", "balanced"),
        bowling=options.get("bowling", "balanced"),
        toss=options.get("toss", "chase"),
    )


def strength(team):
    xi, field = team["xi"], team["field"]
    by_id = {p["id"]: p for p in field}
    batting = []
    for i, p in enumerate(xi):
        pp, mid, death = p["bat"]
        batting.append(
            0.8 * pp + 0.2 * mid
            if i < 2
            else 0.5 * (pp + mid)
            if i == 2
            else 0.7 * mid + 0.3 * death
            if i < 5
            else 0.2 * mid + 0.8 * death
        )
    bowling = [by_id[k]["bowl"][phase(i)] for i, k in enumerate(team["overs"])]
    variety = len({p["style"] for p in field if p["eligible"]} - {"neutral"})
    balance = min(
        100,
        40
        + 10 * variety
        + 3 * sum(p["eligible"] for p in field)
        + 3 * sum(max(p["bat"]) >= 65 for p in xi),
    )
    parts = [
        mean(batting[:3]),
        mean(batting[3:5]),
        mean(batting[5:7]),
        mean(batting[7:]),
        mean(bowling[:6]),
        mean(bowling[6:15]),
        mean(bowling[15:]),
        balance,
        mean([p["field"] for p in field] + [by_id[team["keeper"]]["field"]]),
    ]
    return round(
        sum(x * w for x, w in zip(parts, [15, 15, 10, 5, 12, 12, 16, 10, 5])) / 100, 2
    )
