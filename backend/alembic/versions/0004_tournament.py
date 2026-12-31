"""Save tournament clock and lineup tactics. Refresh existing catalog by stable ID."""

import csv
from pathlib import Path

import sqlalchemy as sa

from alembic import op
from app.modules.players.schemas import PlayerRowSchema

revision = "0004_tournament"
down_revision = "0003_match_sim"


def refresh(restore=False):
    conn = op.get_bind()
    players = sa.Table("players", sa.MetaData(), autoload_with=conn)
    with (Path(__file__).parents[2] / "data" / "IPL_2027_Game_Ready_Final.csv").open(
        encoding="utf-8-sig"
    ) as src:
        profiles = {
            p.external_id: p
            for p in map(PlayerRowSchema.model_validate, csv.DictReader(src))
        }
    updates = []
    for old in conn.execute(
        sa.select(
            players.c.id, players.c.external_id, players.c.sim_stats, players.c.ovr
        )
    ).all():
        profile = profiles.get(old.external_id)
        if not profile:
            continue
        stats = dict(old.sim_stats or {})
        if restore:
            previous = stats.get("_before_season")
            if not previous:
                continue
            rating, stats = previous
        else:
            stats.setdefault("_before_season", [old.ovr, old.sim_stats])
            stats.update(profile.sim_stats)
            rating = profile.ovr
        updates.append({"catalog_id": old.id, "ovr": rating, "sim_stats": stats})
    if updates:
        conn.execute(
            players.update()
            .where(players.c.id == sa.bindparam("catalog_id"))
            .values(ovr=sa.bindparam("ovr"), sim_stats=sa.bindparam("sim_stats")),
            updates,
        )


def upgrade():
    refresh()
    op.add_column("match_sims", sa.Column("season", sa.JSON(), nullable=True))
    op.add_column("match_sim_lineups", sa.Column("tactics", sa.JSON(), nullable=True))


def downgrade():
    refresh(True)
    op.drop_column("match_sim_lineups", "tactics")
    op.drop_column("match_sims", "season")
