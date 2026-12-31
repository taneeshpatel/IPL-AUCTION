import csv
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.modules.matchsim.season import (
    control,
    read_stream,
    report,
    simulate,
    start_season,
    table,
)
from app.modules.matchsim.tactics import prepare, profile, rotation, strength
from app.modules.players.models import Player
from app.modules.players.schemas import PlayerRowSchema
from app.modules.rooms.models import Room, RoomParticipant, RoomPlayer
from tests.conftest import seed_sample_catalog
from tests.test_match_sim import _register

DATA = Path(__file__).parents[1] / "data"
CAT = DATA / "IPL_2027_Game_Ready_Final.csv"


def players():
    with CAT.open(encoding="utf-8-sig") as src:
        return [
            profile(
                SimpleNamespace(
                    id=i,
                    player=PlayerRowSchema.model_validate(row),
                    set_name="Uncapped"
                    if row["game_set"].startswith("U")
                    else "Capped",
                    sold_price=50,
                )
            )
            for i, row in enumerate(csv.DictReader(src), 1)
        ]


def lineups(n=6):
    pool = players()
    teams = {}
    for i in range(n):
        xi = []
        for role, count in [("WK", 1), ("BAT", 4), ("AR", 2), ("BOWL", 4)]:
            for _ in range(count):
                p = next(p for p in pool if p["role"] == role and not p["os"])
                xi.append(p)
                pool.remove(p)
        teams[str(i)] = prepare(xi, [p["id"] for p in xi], {})
    return teams


def test_catalog():
    pp = players()
    assert len(pp) == 467
    assert pp[0]["name"] == "MS Dhoni"
    assert pp[0]["role"] == "WK"
    assert not pp[0]["os"]
    assert all(0 <= p["games"] <= 10 for p in pp)
    assert all(p["form"] == p["ability"] for p in pp if not p["games"])
    assert sum(p["games"] > 0 for p in pp) > 300
    assert max(next(p for p in pp if p["name"] == "Rashid Khan")["bat"]) < 50


def test_season():
    teams = lineups()
    state = start_season(teams, 123, 5)
    games = simulate(123, state["snapshot"])
    assert len(games) == 34
    assert len({(g["home"], g["away"]) for g in games[:30]}) == 30
    assert all(t["played"] == 10 for t in table(teams, games))
    assert sum(t["points"] for t in table(teams, games)) == 60
    for game in games:
        for frame in game["frames"]:
            assert frame["runs"] == sum(e[2] + bool(e[3]) for e in frame["events"])
            assert frame["balls"] == sum(not e[3] for e in frame["events"]) <= 120
            assert frame["wickets"] == sum(bool(e[4]) for e in frame["events"]) <= 10
    initial = report(state, 10000, 33)
    assert initial["frames"][0]["events"] == [] and not initial["history"]
    assert not initial["players"] and not initial["champion"]
    halfway = control(state, "innings", 80)
    assert len(report(halfway, 81)["frames"]) == 2
    full = report(control(halfway, "finish", 90), 90)
    assert full["champion"] == games[-1]["winner"]
    assert sum(p.get("wickets", 0) for p in full["players"]) == sum(
        f["wickets"] for g in games for f in g["frames"][:2]
    )
    read_stream.cache_clear()
    assert report(control(state, "finish", 80), 80) == full
    simulate.cache_clear()
    assert games == simulate(123, state["snapshot"])


def test_rotation_and_impact():
    t = lineups(1)["0"]
    xi = t["xi"]
    assert strength(t) > 0
    ids = [p["id"] for p in xi]
    sub = dict(xi[-1], id=900)
    new = prepare(xi + [sub], ids, dict(impact=900, replace=ids[1]))
    assert new["field"][1] == sub and new["xi"] == xi
    with pytest.raises(ValueError):
        prepare(xi, ids, {"overs": [ids[-1]] * 20})
    for n in (5, 6, 7):
        bowlers = [p for p in xi if p["eligible"]][:n]
        plan = rotation(bowlers)
        assert max(Counter(plan).values()) <= 4 and len(plan) == 20
        assert all(a != b for a, b in zip(plan, plan[1:]))
    with pytest.raises(ValueError):
        prepare([dict(p, os=True) for p in xi], ids, {})


@pytest.mark.asyncio
async def test_shared_playback(client, db_session_factory):
    await seed_sample_catalog(
        db_session_factory, DATA / "auction_sets_with_codes.xlsx", CAT
    )
    host, guest = _register(client, "captain1"), _register(client, "captain2")
    code = client.post(
        "/api/rooms",
        headers=host,
        json=dict(
            team_name="CSK",
            starting_purse=12000,
            min_squad_size=11,
            max_squad_size=18,
            max_overseas=4,
            default_bid_timer=15,
        ),
    ).json()["code"]
    base = f"/api/rooms/{code}"
    client.post(base + "/join", headers=guest, json={"team_name": "MI"})
    base += "/match-sim"
    squads = lineups(2)
    async with db_session_factory() as db:
        room = await db.scalar(select(Room).where(Room.code == code))
        room.status = "COMPLETED"
        participants = (
            await db.scalars(
                select(RoomParticipant).where(RoomParticipant.room_id == room.id)
            )
        ).all()
        rows = (
            await db.execute(
                select(RoomPlayer, Player.name)
                .join(Player)
                .where(RoomPlayer.room_id == room.id)
            )
        ).all()
        for i, p in enumerate(participants):
            names = {player["name"] for player in squads[str(i)]["xi"]}
            for rp, name in rows:
                if name in names:
                    rp.sold_to_participant_id = p.id
                    rp.sold_price = 50
                    rp.status = "SOLD"
        await db.commit()
    response = client.post(base + "/start?tournament=true", headers=host)
    assert response.status_code == 200, response.text
    for actor in (host, guest):
        ids = [
            p["room_player_id"]
            for p in client.get(base, headers=actor).json()["my_squad"]
        ]
        res = client.put(base + "/lineup", headers=actor, json={"room_player_ids": ids})
        assert res.status_code == 200, res.text
    assert res.json()["status"] == "LIVE"
    payload = {"action": "match", "expected_match": 0}
    assert (
        client.post(base + "/control", headers=guest, json=payload).status_code == 403
    )
    assert (
        client.post(base + "/control", headers=host, json=payload).json()["season"][
            "finished"
        ]
        == 1
    )
    assert client.post(base + "/control", headers=host, json=payload).status_code == 409
    final = client.post(
        base + "/control", headers=host, json={"action": "finish", "expected_match": 1}
    ).json()
    assert final["status"] == "DONE"
    assert client.get(base, headers=guest).json()["season"] == final["season"]


def test_clock_pause_and_large_league():
    teams = lineups(3)
    state = start_season(teams, 99, 10)
    live = control(state, "5", 10)
    paused = control(live, "0", 12)
    assert len(report(paused, 500)["frames"][0]["events"]) == 10
    assert len(report(control(paused, "finish", 510), 511)["history"]) == 8
    assert report(control(paused, "match", 520), 520, 0)["index"] == 0


def test_recent_form_and_ratings():
    from datetime import date

    from refresh_ratings import rate

    with CAT.open(encoding="utf-8-sig") as file:
        row = next(csv.DictReader(file))
    good = [20, 65, 12, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0, 20]
    bad = [20, 5, 0, 16, 1, 0, 0, 0, 0, 0, 0, 0, 0, 20]
    cutoff = date(2026, 12, 31)

    def run(a, b):
        return rate(
            row.copy(),
            [(f"2026-12-{31 - i}", str(i), a if i < 5 else b) for i in range(10)],
            cutoff,
        )

    assert run(good, bad)["form"] > run(bad, good)["form"]
    assert run(good, good)["ovr"] > run(bad, bad)["ovr"]
    assert rate(row.copy(), [], cutoff)["form"] == int(row["ability"])


def test_illegal_selections():
    xi = lineups(1)["0"]["xi"]
    ids = [p["id"] for p in xi]
    for bad in (
        [dict(p, role="BAT") for p in xi],
        [dict(p, eligible=False) for p in xi],
    ):
        with pytest.raises(ValueError):
            prepare(bad, ids, {})
    with pytest.raises(ValueError):
        prepare(xi, ids, {"keeper": ids[-1]})
    with pytest.raises(ValueError):
        prepare(xi, ids, {"captain": 900})
    with pytest.raises(ValueError):
        prepare(xi, ids, {"impact": ids[1], "replace": ids[2]})
    with pytest.raises(ValueError):
        prepare(xi, ids, {"overs": [i for i in ids[-5:] for _ in range(4)]})
