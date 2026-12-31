"""Offline Cricsheet importer. Run from backend, passing a folder of *_json.zip archives."""

import csv
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

DATA = Path(__file__).parent / "data"
CATALOG = DATA / "IPL_2027_Game_Ready_Final.csv"
PHASES = ("pp", "mid", "death")


def collect(folder, cutoff):
    games = defaultdict(list)
    seen = set()
    for path in sorted(folder.glob("*.zip")):
        with ZipFile(path) as archive:
            for line in archive.read("README.txt").decode().splitlines():
                parts = line.split(" - ")
                if len(parts) < 6 or parts[3] != "male" or parts[4] in seen:
                    continue
                day = date.fromisoformat(parts[0])
                if not 0 <= (cutoff - day).days <= 365:
                    continue
                match = json.loads(archive.read(parts[4] + ".json"))
                info = match["info"]
                if info["overs"] != 20 or info["balls_per_over"] != 6:
                    continue
                seen.add(parts[4])
                ids = info["registry"]["people"]
                stats = defaultdict(lambda: [0] * 14)
                for innings in match["innings"]:
                    if innings.get("super_over"):
                        continue
                    for over in innings["overs"]:
                        for ball in over["deliveries"]:
                            bat = stats[ids[ball["batter"]]]
                            bowl = stats[ids[ball["bowler"]]]
                            extras = ball.get("extras", {})
                            legal = not ("wides" in extras or "noballs" in extras)
                            runs = ball["runs"]["batter"]
                            bat[0] += "wides" not in extras
                            bat[1] += runs
                            bat[2] += runs in (4, 6)
                            bat[3] += legal and not runs
                            bowl[5] += legal
                            bowl[6] += (
                                runs + extras.get("wides", 0) + extras.get("noballs", 0)
                            )
                            bowl[7] += legal and not ball["runs"]["total"]
                            bowl[8] += runs in (4, 6)
                            for w in ball.get("wickets", []):
                                if w["kind"] not in ("retired hurt", "retired not out"):
                                    stats[ids[w["player_out"]]][4] += 1
                                if w["kind"] in (
                                    "bowled",
                                    "caught",
                                    "lbw",
                                    "stumped",
                                    "caught and bowled",
                                    "hit wicket",
                                ):
                                    bowl[9] += 1
                                for f in w.get("fielders", []):
                                    if f.get("name") in ids:
                                        stats[ids[f["name"]]][10] += 1
                            if over["over"] >= 15:
                                bowl[11] += legal
                                bat[12] += "wides" not in extras
                            elif over["over"] < 6:
                                bat[13] += "wides" not in extras
                for uid, values in stats.items():
                    games[uid].append((day.isoformat(), parts[4], values))
    return games


def bound(x):
    return round(max(20, min(99, x)))


def rate(row, recent, cutoff):
    """Shrink noisy rates toward the player's prior. Never score a DNB as a duck."""
    base = int(row.get("ability") or row["ovr"])
    recent = sorted(recent, reverse=True)[:10]
    values = [0.0] * 14
    for i, (day, _, stats) in enumerate(recent):
        weight = 0.5 / 3 if i < 3 else 0.3 / 4 if i < 7 else 0.2 / 3
        weight *= 10 * 0.5 ** ((cutoff - date.fromisoformat(day)).days / 180)
        for j, count in enumerate(stats):
            values[j] += weight * count
    (
        balls,
        runs,
        boundaries,
        dots,
        outs,
        legal,
        conceded,
        stops,
        hit,
        wkts,
        field,
        death,
        finish,
        opening,
    ) = values
    bat = int(row["bat_ovr"])
    bowl = int(row["bowl_ovr"])
    batting = (
        26 * runs
        + 24 * boundaries
        - 18 * dots
        - 85 * outs
        + 46 * balls
        - 5 * finish
        - 1.5 * opening
        + 65 * bat
    ) / (balls + 65)
    bowling = (
        92 * legal
        - 15 * conceded
        + 18 * stops
        - 18 * hit
        + 130 * wkts
        + 4 * death
        + 75 * bowl
    ) / (legal + 75)
    bat_form, bowl_form = bound(batting), bound(bowling)

    def combine(b, w):
        if row["role"] == "AR":
            return 0.55 * b + 0.45 * w
        return w if row["role"] == "B" else b

    role_effect = combine(bat_form - bat, bowl_form - bowl)
    phase = [combine(int(row["bat_" + p]), int(row["bowl_" + p])) for p in PHASES]
    # Upside is a model estimate of peak output, not a scouting or age grade.
    peaks = [
        combine(
            min(14, max(0, v[1] - 1.45 * v[0]) * 0.45),
            min(14, max(0, 4 * v[9] + 0.3 * (1.4 * v[5] - v[6]))),
        )
        for _, _, v in recent
    ]
    upside = max(phase) + 4 + sum(sorted(peaks, reverse=True)[:3]) / 3
    potential = bound(max(base + 2, upside))
    form = bound(base + role_effect)
    overall = 0.45 * base + 0.25 * form + 0.2 * sum(phase) / 3 + 0.1 * potential
    row.update(
        ability=base,
        ovr=bound(overall),
        potential=potential,
        form=form,
        bat_form=bat_form,
        bowl_form=bowl_form,
        form_games=len(recent),
        last_seen=recent[0][0] if recent else "",
        as_of=cutoff.isoformat(),
        form_matches="|".join(x[1] for x in recent),
        fielding=bound(72 + min(12, field * 1.4) + (4 if row["role"] == "WK" else 0)),
    )
    return row


def refresh(folder, cutoff):
    games = collect(folder, cutoff)
    with CATALOG.open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not games:
        raise ValueError("No T20 matches in this date window")
    ids = [p["cricsheet_id"] for p in rows if p["cricsheet_id"]]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate Cricsheet IDs in catalog")
    for p in rows:
        rate(p, games.get(p["cricsheet_id"], []), cutoff)
    tmp = CATALOG.with_suffix(".tmp")
    with tmp.open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    tmp.replace(CATALOG)
    print(
        len(rows), "profiles,", sum(bool(p["form_games"]) for p in rows), "with matches"
    )


if __name__ == "__main__":
    refresh(Path(sys.argv[1]), date.fromisoformat(sys.argv[2]))
