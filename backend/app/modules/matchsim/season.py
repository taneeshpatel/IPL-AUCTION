"""Pure seeded T20 season. A shared server clock determines which balls are visible."""

import base64
import json
import random
import zlib
from collections import Counter, defaultdict
from functools import lru_cache

from .tactics import phase, strength

# Ground, scoring adjustment, preferred bowling style, second innings adjustment.
GROUNDS = [
    ("Wankhede", 3, "pace", 3),
    ("Chepauk", -4, "spin", 0),
    ("Chinnaswamy", 7, "neutral", 1),
    ("Eden Gardens", 1, "neutral", 3),
    ("Ekana", -6, "spin", 0),
    ("Dharamsala", -2, "pace", 1),
    ("Hyderabad", 6, "neutral", 0),
    ("Ahmedabad", 0, "neutral", 1),
]


def clamp(x, lo, hi):
    return min(hi, max(lo, x))


def innings(
    rng, batting, bowling, teams, ground, condition, target=None, super_over=False
):
    attack, defence = teams[batting], teams[bowling]
    lineup = attack["xi"]
    field = {p["id"]: p for p in defence["field"]}
    limit, max_out = (6, 2) if super_over else (120, 10)
    striker, partner = 0, 1
    score = lost = legal = 0
    events = []
    free_hit = False
    spell = Counter()
    faced = Counter()
    while legal < limit and lost < max_out and (target is None or score < target):
        over = 19 if super_over else legal // 6
        period = phase(over)
        p = lineup[striker]
        q = field[defence["overs"][over]]
        a, b = p["id"], q["id"]
        pitch = ground[1] + (ground[3] if target else 0)
        if ground[2] != "neutral" and q["style"] == ground[2]:
            pitch -= 6
        edge = (
            p["bat"][period] - q["bowl"][period] + condition[a] - condition[b] + pitch
        )
        edge += min(3, faced[a] / 6) - max(0, spell[b] - 18) * 0.4
        risk = {"balanced": 0, "attack": 1, "protect": -1}[attack["batting"]]
        risk += (0.5, 0, 1.1)[period] - 0.12 * max(0, lost - legal / 18)
        if target:
            risk += clamp(((target - score) / (limit - legal) - 1.45) * 1.4, -1, 2)
        bowl_risk = {"balanced": 0, "attack": 1, "contain": -1}[defence["bowling"]]
        advantage = clamp(edge, -40, 35)
        wicket = clamp(
            0.056 - 0.001 * advantage + 0.012 * risk + 0.008 * bowl_risk, 0.012, 0.145
        )
        boundary = clamp(
            0.178 + 0.003 * advantage + 0.039 * risk + 0.014 * bowl_risk, 0.04, 0.39
        )
        if free_hit:
            wicket, boundary = 0, boundary + 0.1
        roll = rng.random()
        extra = ""
        runs = 0
        dismissal = ""
        fielder = ""
        if roll < 0.041:
            extra = "wd" if roll < 0.034 else "nb"
            free_hit = free_hit or extra == "nb"
        else:
            free_hit = False
            legal += 1
            spell[b] += 1
            faced[a] += 1
            if roll < 0.041 + wicket:
                dismissal = rng.choice(
                    [
                        "caught",
                        "caught",
                        "bowled",
                        "lbw",
                        "caught",
                        "stumped" if q["style"] == "spin" else "bowled",
                    ]
                )
                if dismissal in ("caught", "stumped"):
                    f = (
                        field[defence["keeper"]]
                        if dismissal == "stumped"
                        else rng.choice(list(field.values()))
                    )
                    if rng.random() > 0.74 + f["field"] * 0.0025:
                        dismissal = ""
                        runs = 1
                    else:
                        fielder = f["name"]
                if dismissal:
                    lost += 1
                    striker = lost + 1
            elif roll < 0.041 + wicket + boundary:
                runs = 6 if rng.random() < 0.35 + 0.045 * risk else 4
            else:
                runs = rng.choices([0, 1, 2, 3], [39 - advantage * 0.28, 49, 11, 1])[0]
        score += runs + bool(extra)
        if runs % 2:
            striker, partner = partner, striker
        if not extra and legal % 6 == 0:
            striker, partner = partner, striker
        events.append(
            [p["name"], q["name"], runs, extra, dismissal, fielder, score, lost, legal]
        )
    return dict(
        team=batting,
        opponent=bowling,
        runs=score,
        wickets=lost,
        balls=legal,
        super_over=super_over,
        events=events,
    )


def update_stats(frames, stats):
    for frame in frames:
        for a, b, r, x, w, f, *_ in frame["events"]:
            bat, bowl = stats[a], stats[b]
            bat["runs"] += r
            bat["balls"] += not x
            bat["sixes"] += r == 6
            bat["fours"] += r == 4
            bat["outs"] += bool(w)
            bowl["legal"] += not x
            bowl["conceded"] += r + bool(x)
            bowl["wickets"] += bool(w)
            if f:
                stats[f]["fielding"] += 1


def points(s):
    return round(
        s["runs"]
        + 2 * s["sixes"]
        + 22 * s["wickets"]
        + 6 * s["fielding"]
        + 0.35 * (s["legal"] * 1.45 - s["conceded"]),
        1,
    )


def play(rng, teams, home, away, stage, mood):
    ground = rng.choice(GROUNDS)
    toss = rng.choice([home, away])
    first = toss if teams[toss]["toss"] == "bat" else (home if toss == away else away)
    second = away if first == home else home
    condition = {}
    for side in [home, away]:
        for p in teams[side]["xi"] + teams[side]["field"]:
            if p["id"] not in condition:
                spread = 2 + max(0, p["potential"] - p["ability"]) * 0.3
                condition[p["id"]] = mood[p["name"]] + clamp(
                    rng.gauss(0, spread), -10, 10
                )
    frames = []
    for attempt in range(12):
        one = innings(
            rng, first, second, teams, ground, condition, super_over=attempt > 0
        )
        two = innings(
            rng, second, first, teams, ground, condition, one["runs"] + 1, attempt > 0
        )
        frames.extend([one, two])
        if one["runs"] != two["runs"]:
            winner = first if one["runs"] > two["runs"] else second
            break
        first, second = second, first
    else:
        winner = rng.choice([first, second])
    stats = defaultdict(Counter)
    update_stats(frames[:2], stats)
    for name, s in stats.items():
        performance = (
            s["runs"]
            - 1.35 * s["balls"]
            + 9 * s["wickets"]
            + 1.4 * s["legal"]
            - s["conceded"]
            - 5 * s["outs"]
        )
        mood[name] = clamp(
            0.65 * mood[name]
            + performance / 7
            - 0.04 * max(0, s["balls"] + s["legal"] - 40),
            -5,
            5,
        )
    return dict(
        stage=stage,
        home=home,
        away=away,
        ground=ground[0],
        toss=toss,
        choice=teams[toss]["toss"],
        frames=frames,
        winner=winner,
        star=max(stats, key=lambda n: points(stats[n])),
        length=sum(len(f["events"]) for f in frames),
    )


def table(names, games):
    totals = {n: Counter() for n in names}
    for game in games:
        if game["stage"] != "League":
            continue
        totals[game["winner"]]["wins"] += 1
        for f in game["frames"][:2]:
            a, b = totals[f["team"]], totals[f["opponent"]]
            balls = 120 if f["wickets"] == 10 else f["balls"]
            a["played"] += 1
            a["runs"] += f["runs"]
            a["balls"] += balls
            b["against"] += f["runs"]
            b["bowled"] += balls
    rows = []
    for name, s in totals.items():
        nrr = 6 * (s["runs"] / max(1, s["balls"]) - s["against"] / max(1, s["bowled"]))
        rows.append(
            dict(
                team=name,
                played=s["played"],
                won=s["wins"],
                points=2 * s["wins"],
                nrr=nrr,
            )
        )
    return sorted(rows, key=lambda r: (-r["points"], -r["nrr"], r["team"]))


def schedule(names):
    ring = list(names)
    if len(ring) % 2:
        ring.append(None)
    pairs = []
    for _ in range(len(ring) - 1):
        for a, b in zip(ring[: len(ring) // 2], reversed(ring)):
            if a and b:
                pairs.append((a, b))
        ring.insert(1, ring.pop())
    return pairs + [(b, a) for a, b in pairs]


@lru_cache(maxsize=8)
def simulate(seed, snapshot):
    teams = json.loads(snapshot)
    rng = random.Random(seed)
    mood = Counter()
    games = []

    def fixture(a, b, stage):
        game = play(rng, teams, a, b, stage, mood)
        games.append(game)
        return game["winner"], b if game["winner"] == a else a

    for a, b in schedule(teams):
        fixture(a, b, "League")
    order = [r["team"] for r in table(teams, games)]
    if len(order) >= 4:
        a, loser = fixture(*order[:2], "Qualifier 1")
        survivor, _ = fixture(*order[2:4], "Eliminator")
        b, _ = fixture(loser, survivor, "Qualifier 2")
    elif len(order) == 3:
        a = order[0]
        b, _ = fixture(*order[1:], "Eliminator")
    else:
        a, b = order
    fixture(a, b, "Final")
    return games


def awards(teams, games):
    stats = defaultdict(Counter)
    players = {}
    for name, t in teams.items():
        for p in t["xi"] + t["field"]:
            players[p["name"]] = (p, name)
    for game in games:
        update_stats(game["frames"][:2], stats)
    result = {}
    criteria = {
        "Orange Cap": lambda s, p: s["runs"],
        "Purple Cap": lambda s, p: s["wickets"],
        "Most sixes": lambda s, p: s["sixes"],
        "MVP": lambda s, p: points(s),
        "Emerging player": lambda s, p: points(s) if p["uncapped"] else None,
        "Best value · points/Cr": lambda s, p: round(100 * points(s) / p["price"], 1),
        "Economy · min 4 overs": lambda s, p: (
            round(6 * s["conceded"] / s["legal"], 2) if s["legal"] >= 24 else None
        ),
    }
    for title, metric in criteria.items():
        values = {n: metric(s, players[n][0]) for n, s in stats.items()}
        values = {n: v for n, v in values.items() if v is not None}
        if values:
            best = min if title.startswith("Economy") else max
            name = best(values, key=values.get)
            result[title] = [name, players[name][1], values[name]]
    return result, [dict(name=n, team=players[n][1], **s) for n, s in stats.items()]


def start_season(teams, seed, now):
    # Store the completed fixture stream once, so upgrades and restarts can
    # never change an already simulated match. Never expose future events.
    snapshot = json.dumps(teams, sort_keys=True)
    games = simulate(seed, snapshot)
    blob = zlib.compress(json.dumps(games, separators=(",", ":")).encode(), level=3)
    return dict(
        snapshot=snapshot,
        stream=base64.b64encode(blob).decode(),
        offset=0,
        speed=0,
        at=now,
    )


@lru_cache(maxsize=6)
def read_stream(encoded):
    return json.loads(zlib.decompress(base64.b64decode(encoded)))


def timeline(season, now):
    games = read_stream(season["stream"])
    cursor = season["offset"] + int(max(0, now - season["at"]) * season["speed"])
    for i, game in enumerate(games):
        if cursor < game["length"]:
            return games, i, cursor
        cursor -= game["length"]
    return games, len(games), 0


def control(season, action, now):
    games, i, ball = timeline(season, now)
    offset = sum(g["length"] for g in games[:i])
    speed = season["speed"]
    if i == len(games):
        raise ValueError("Season already complete")
    if action == "finish":
        offset = sum(g["length"] for g in games)
    elif action == "match":
        offset += games[i]["length"]
    elif action == "innings":
        for frame in games[i]["frames"]:
            length = len(frame["events"])
            offset += length
            if ball < length:
                break
            ball -= length
    else:
        speed = int(action)
        offset += ball
    return dict(season, at=now, offset=offset, speed=speed)


@lru_cache(maxsize=24)
def completed_stats(stream, snapshot, count):
    # Shared across viewers until the next fixture completes.
    teams = json.loads(snapshot)
    games = read_stream(stream)[:count]
    return table(teams, games), awards(teams, games)


def report(season, now, replay=None):
    games, i, ball = timeline(season, now)
    teams = json.loads(season["snapshot"])
    complete = i == len(games)
    index = replay if replay is not None and 0 <= replay < i else min(i, len(games) - 1)
    game = games[index]
    played = games[:i]
    standings, (prizes, leaders) = completed_stats(
        season["stream"], season["snapshot"], i
    )
    remaining = game["length"] if index < i else ball
    frames = []
    for f in game["frames"]:
        events = f["events"][:remaining]
        frames.append(dict(team=f["team"], super_over=f["super_over"], events=events))
        remaining -= len(events)
        if len(events) < len(f["events"]):
            break
    history = [
        dict(
            stage=g["stage"],
            home=g["home"],
            away=g["away"],
            winner=g["winner"],
            star=g["star"],
            scores=[[f["team"], f["runs"], f["wickets"]] for f in g["frames"]],
        )
        for g in played
    ]
    return dict(
        index=index,
        finished=i,
        total=len(games),
        speed=season["speed"],
        history=history,
        opponent=game["frames"][0]["opponent"],
        stage=game["stage"],
        ground=game["ground"],
        toss=game["toss"],
        choice=game["choice"],
        frames=frames,
        table=standings,
        awards=prizes,
        players=leaders,
        fixtures=schedule(teams)[i:],
        champion=games[-1]["winner"] if complete else None,
        teams={
            n: dict(
                strength=strength(t),
                captain=t["captain"],
                keeper=t["keeper"],
                xi=[[p["id"], p["name"]] for p in t["xi"]],
                field=[p["name"] for p in t["field"]],
                overs=t["overs"],
                fieldIds=[p["id"] for p in t["field"]],
            )
            for n, t in teams.items()
        },
    )
