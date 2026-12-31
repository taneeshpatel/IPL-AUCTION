# IPL auction tournament

## Deployment

The Render service uses the backend directory. Take a Neon backup before changing the schema. Run the following once from backend with the deployment database URL, before starting the updated API.

```sh
python -m alembic upgrade head
```

Revision 0004 adds the season and tactics JSON columns and refreshes existing catalog rows by external ID. It keeps the original ratings for legacy results. The test upgrade used SQLite. Check the migration against a staging copy of your PostgreSQL database before rolling it out.

For a fresh database, or to apply a subsequent catalog update, run the normal non-destructive import.

```sh
python -m app.modules.players.csv_loader
```

Never use the importer's `--override` flag on a database with saved rooms. It deletes auction history. Keep one Uvicorn worker as the auction server uses in-memory timers. Deploy the Vercel build after the API. The existing CORS, API and WebSocket settings still apply.

## Playing

- Finish an auction with at least two teams. Every team needs a legal XI with at least seven domestic players, a wicketkeeper, and five bowling options. The limit is four overseas players in each XI. A bowler or all-rounder needs at least one bowling phase rated 50 or better.
- The host starts Match Sim. Pick the batting order and tactics. The captain is a designation without an artificial rating boost. The designated keeper handles stumpings. Set batting and bowling risk, the decision on winning a toss and an optional substitute. The same plan is used in every match.
- The chosen XI bats. The substitute comes from the bench and fields in place of one batter. The substitution runs in reverse when chasing. Both lineups must be legal. A side with four overseas players must pick a domestic substitute.
- Assign all 20 overs or let the server allocate them from the death overs backwards. Maximum four overs per bowler and no consecutive overs.
- Once everyone submits, the host starts the paused tournament with a speed button. 1× advances one delivery per second, including extras. Skip innings, match or season for everyone. Fixtures lets individual viewers reopen completed scorecards.
- Every pairing plays twice. Wins earn two points. Net run rate counts all-out innings as 20 overs and excludes Super Overs. Exact ties on points and NRR use alphabetical team order. Four or more teams use two qualifiers, an eliminator and a final. Three teams use one eliminator and a final. Two teams play a final after the league.
- Super Overs settle tied matches. Regular innings count for awards. The emerging player award uses uncapped auction sets. Value is performance points per crore. The chase probability line is an illustrative estimate.
- The server simulates the schedule when the last XI is locked and saves a compressed event stream. Clients poll shared playback. Controls never reroll results. Once locked, no in-match or between-match substitutions beyond the submitted Impact Player plan are available.

## Rating source and refresh

Derived from [Cricsheet match data](https://cricsheet.org/downloads/) and the [Cricsheet Register](https://cricsheet.org/register/). See [source licensing](https://cricsheet.org/licensing/). Identifiers link to people in the register. The weights, potential estimates, venue effects, traits and match model are specific to this simulator.

The bundled cutoff is 2026-12-31. The most recent source archive match was 2026-12-21. Coverage varies by competition. The original catalog ability and phase inputs remain in the CSV alongside the new overall. Of 466 profiles, 369 have matched recent activity, including 223 with ten matches. The other 97 have neutral form. No missing results are filled with invented performances.

To refresh, put Cricsheet JSON ZIP files in a separate directory. The current build used ipl, sma, t20s_male, bbl, cpl, psl, bpl, lpl, mlc, sat, ilt, ntb and ssm. Check unresolved names against player IDs and team lists before filling missing cricsheet_id values. From backend run the following, substituting the archive directory and cutoff.

```sh
python refresh_ratings.py /path/to/archives 2026-12-31
python -m pytest -q
```

The importer deduplicates matches and uses up to ten recent T20 records per player in the previous 365 days. It weights the latest three, following four and oldest three at 50%, 30% and 20%, with an additional 180-day half-life. Batting uses scoring rate, boundaries, dots, dismissals and phase exposure. Bowling uses conceded runs, dots, wickets, boundary rate and death exposure. Low-volume estimates shrink toward baseline ability. The model does not normalize competition strength.

The neutral overall uses 45% original ability, 25% recent form, 20% phase profile and 10% estimated upside. The neutral 45% includes the 5% conditions allowance. Actual match play applies venue modifiers separately and uses the relevant skill for each phase. Potential is a model of performance upside derived from peak phases and recent standout innings or spells. It does not estimate a player's age or future career growth. Fielding uses recorded involvements as a proxy. In-season form persists between fixtures with a cap of ±5.

Displayed strength weights top order, middle, finishing and depth at 15/15/10/5, bowling phases at 12/12/16, team balance at 10 and fielding at 5. Match outcomes come from simulated deliveries. Existing classic rooms continue to use their original rating logic. The new frontend requests the tournament through `POST /api/rooms/{code}/match-sim/start?tournament=true`.

