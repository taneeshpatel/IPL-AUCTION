import { useState } from "react";
import { Trophy } from "lucide-react";
import { Button } from "../ui/Button";
import "./season.css";

const overs = (n) => Math.floor(n / 6) + "." + (n % 6);
const mark = (e) => (e[4] ? "W" : e[3] || e[2] || "·");
const total = (frame) => frame.events.at(-1)?.slice(6) ?? [0, 0, 0];

function Grid({ columns, rows }) {
  return (
    <div className="season-scroll">
      <table>
        <thead>
          <tr>
            {columns.map((c) => (
              <th key={c}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((c, j) => (
                <td key={j}>{c}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Card({ frame, team }) {
  const bat = new Map(),
    bowl = new Map(),
    stands = [];
  let partnership = 0,
    extras = 0;
  for (const [a, b, r, x, w, f] of frame.events) {
    if (!bat.has(a)) bat.set(a, { r: 0, b: 0, f: 0, s: 0, out: "not out" });
    if (!bowl.has(b)) bowl.set(b, { r: 0, b: 0, w: 0 });
    const p = bat.get(a),
      q = bowl.get(b);
    p.r += r;
    p.b += Number(!x);
    p.f += Number(r === 4);
    p.s += Number(r === 6);
    extras += Number(!!x);
    q.r += r + Number(!!x);
    q.b += Number(!x);
    partnership += r + Number(!!x);
    if (w) {
      q.w++;
      p.out = [w, f, "b.", b].filter(Boolean).join(" ");
      stands.push(partnership);
      partnership = 0;
    }
  }
  return (
    <details>
      <summary>
        {frame.team} · {frame.super_over ? "Super Over" : "Scorecard"} · {total(frame).slice(0, 2).join("/")}
      </summary>
      <Grid
        columns={["Batter", "Dismissal", "R", "B", "4s", "6s", "SR"]}
        rows={[...bat].map(([name, p]) => [
          name,
          p.out,
          p.r,
          p.b,
          p.f,
          p.s,
          p.b ? ((p.r * 100) / p.b).toFixed(1) : "–",
        ])}
      />
      <p>
        Extras {extras} · Partnerships {[...stands, partnership].join(" / ")}
      </p>
      <p className="muted">
        Yet to face a ball ·{" "}
        {team.xi
          .map((x) => x[1])
          .filter((n) => !bat.has(n))
          .join(", ") || "None"}
      </p>
      <Grid
        columns={["Bowler", "O", "R", "W", "Econ"]}
        rows={[...bowl].map(([name, p]) => [
          name,
          overs(p.b),
          p.r,
          p.w,
          p.b ? ((p.r * 6) / p.b).toFixed(2) : "–",
        ])}
      />
    </details>
  );
}

function Charts({ frames }) {
  const [mode, setMode] = useState("Worm");
  const balls = frames.flatMap((f) => f.events);
  if (!balls.length) return null;
  const peak = Math.max(200, ...frames.map((f) => total(f)[0]));
  const target = total(frames[0])[0] + 1;
  return (
    <div className="season-charts">
      <div className="season-actions">
        {["Worm", "Manhattan", "Chase chance"].map((x) => (
          <Button key={x} size="sm" variant={mode === x ? "gold" : "ghost"} onClick={() => setMode(x)}>
            {x}
          </Button>
        ))}
      </div>
      {mode === "Chase chance" && frames.length < 2 ? (
        <p>Available from the second innings.</p>
      ) : (
        <svg viewBox="0 0 600 142" role="img" aria-label={mode + " by over"}>
          {[0, 1, 2, 3, 4].map((i) => (
            <path key={i} stroke="var(--line-strong)" d={"M0 " + (8 + 30 * i) + "h600"} />
          ))}
          {frames.slice(0, 2).map((frame, i) => {
            const color = i ? "var(--info)" : "var(--gold)";
            if (mode === "Manhattan") {
              const scores = Array(20).fill(0);
              let over = 0;
              frame.events.forEach((e) => {
                scores[over] += e[2] + Number(!!e[3]);
                over = Math.floor(e[8] / 6);
              });
              return scores.map((r, j) => (
                <rect key={j} x={j * 30 + 3 + i * 12} y={128 - r * 3} height={r * 3} width={11} fill={color}>
                  <title>
                    Over {j + 1} · {r}
                  </title>
                </rect>
              ));
            }
            if (mode === "Chase chance" && !i) return null;
            const points = frame.events.map((e) => {
              const [r, w, b] = e.slice(6);
              const probability =
                r >= target
                  ? 1
                  : b === 120 || w === 10
                    ? 0
                    : 1 /
                      (1 +
                        Math.exp(
                          (target - r - (120 - b) * (1.54 - 0.045 * w)) /
                            Math.max(3, Math.sqrt(120 - b) * 2.3),
                        ));
              return [5 * b, 128 - 120 * (mode === "Worm" ? r / peak : probability)].join(",");
            });
            return (
              <polyline key={i} points={points.join(" ")} fill="none" stroke={color} strokeWidth="2.5" />
            );
          })}
          {[1, 5, 10, 15, 20].map((n) => (
            <text key={n} x={n * 30 - 6} y={141} textAnchor="end" fontSize="10" fill="var(--text-muted)">
              {n}
            </text>
          ))}
        </svg>
      )}
      <small className="muted">
        {mode === "Chase chance"
          ? "Estimated chase probability · 0–100% · regulation innings"
          : mode === "Worm"
            ? "Runs by over · 0–" + peak
            : "Runs each over · grid every 10 runs"}
      </small>
    </div>
  );
}

export function Tournament({ data: d, host, control, busy, replay, select }) {
  const [tab, setTab] = useState("Match");
  const frame = d.frames.at(-1),
    finished = d.history[d.index];
  const [runs, wickets, balls] = total(frame);
  const chasing = d.frames.length % 2 === 0;
  const firstTotal = total(d.frames.at(-2) || frame)[0];
  const margin =
    finished &&
    (frame.super_over
      ? "in a Super Over"
      : runs > firstTotal
        ? "by " + (10 - wickets) + " wicket" + (wickets === 9 ? "" : "s")
        : "by " + (firstTotal - runs) + " run" + (firstTotal - runs === 1 ? "" : "s"));
  const target = chasing ? total(d.frames.at(-2))[0] + 1 : 0;
  const controls = [
    ["0", "Pause"],
    ["1", "1×"],
    ["5", "5×"],
    ["20", "20×"],
    ["100", "100×"],
    ["innings", "Skip innings"],
    ["match", "Skip match"],
    ["finish", "Finish season"],
  ];
  return (
    <div className="season">
      {d.champion && (
        <div className="sim-champ">
          <Trophy color="var(--gold)" />
          <h2 className="sim__title">{d.champion} win the title</h2>
        </div>
      )}
      <div className="season-actions">
        {["Match", "Table", "Fixtures", "Awards", "Squads"].map((t) => (
          <Button key={t} variant={tab === t ? "gold" : "outline"} size="sm" onClick={() => setTab(t)}>
            {t}
          </Button>
        ))}
      </div>
      {replay != null && (
        <Button
          variant="outline"
          onClick={() => {
            select(null);
            setTab("Match");
          }}
        >
          Return to {d.champion ? "final" : "live match"}
        </Button>
      )}
      {tab === "Match" && (
        <>
          <div className="season-panel">
            <div className="eyebrow">
              {d.stage} · {d.index + 1} / {d.total} · {d.ground} ·{" "}
              {finished ? "Result" : d.speed ? d.speed + "× live" : "Paused"}
            </div>
            <p className="season-toss" key={d.index}>
              {d.toss} won the toss and chose to {d.choice}.
            </p>
            <div className="season-grid">
              {d.frames.map((f, i) => (
                <div key={i} style={{ color: i % 2 ? "var(--info)" : "var(--gold)" }}>
                  <strong>
                    {f.team} {f.super_over ? "· Super Over" : ""}
                  </strong>
                  <div className="season-score">
                    {total(f).slice(0, 2).join("/")} <small>{overs(total(f)[2])} ov</small>
                  </div>
                </div>
              ))}
            </div>
            {d.frames.length === 1 && <p>Bowling · {d.opponent}</p>}
            {finished ? (
              <strong>
                {finished.winner} won {margin} · Player of the match · {finished.star}
              </strong>
            ) : (
              chasing && (
                <strong>
                  {frame.team} need {target - runs} off {(frame.super_over ? 6 : 120) - balls} balls
                </strong>
              )
            )}
            <div className="season-actions">
              {frame.events.slice(-12).map((e, i) => (
                <b
                  className="season-ball"
                  key={i}
                  style={{ color: e[4] ? "var(--danger)" : e[2] >= 4 ? "var(--gold)" : undefined }}
                >
                  {mark(e)}
                </b>
              ))}
            </div>
            {!finished && host && replay == null && (
              <div className="season-actions">
                {controls.map(([a, title]) => (
                  <Button
                    key={a}
                    size="sm"
                    variant={a === String(d.speed) ? "gold" : "outline"}
                    disabled={busy || a === String(d.speed)}
                    onClick={() => {
                      if (
                        a !== "finish" ||
                        window.confirm("Simulate all remaining fixtures and reveal the champions?")
                      )
                        control(a);
                    }}
                  >
                    {title}
                  </Button>
                ))}
              </div>
            )}
            {!host && !finished && !d.speed && <p>Waiting for the host to start playback.</p>}
          </div>
          <Charts frames={d.frames} />
          {d.frames.map((f, i) => (
            <Card key={d.index + "-" + i} frame={f} team={d.teams[f.team]} />
          ))}
          <h3 className="section-title">Commentary · {frame.team}</h3>
          <div className="season-feed">
            {[...frame.events].reverse().map(([a, b, r, x, w, f, s, k, l], i) => (
              <p key={i}>
                <b>{overs(l)}</b> {b} to {a} ·{" "}
                {w
                  ? w + " " + f
                  : x === "nb"
                    ? "No-ball · free hit"
                    : x
                      ? "Wide"
                      : r === 6
                        ? "Six!"
                        : r === 4
                          ? "Four!"
                          : r === 0
                            ? "Dot ball"
                            : r + " run" + (r === 1 ? "" : "s")}{" "}
                · {s}/{k}
              </p>
            ))}
          </div>
        </>
      )}
      {tab === "Table" && (
        <>
          <h3 className="section-title">League standings</h3>
          <Grid
            columns={["Team", "P", "W", "L", "NRR", "Pts"]}
            rows={d.table.map((t) => [t.team, t.played, t.won, t.played - t.won, t.nrr.toFixed(3), t.points])}
          />
          <p className="muted">Two points per win. Teams level on points are separated by net run rate.</p>
        </>
      )}
      {tab === "Fixtures" && (
        <>
          {d.history.map((g, i) => (
            <div key={i} className="season-fixture">
              <span>
                {i + 1} · {g.stage} · {g.scores.map(([n, r, w]) => n + " " + r + "/" + w).join(" · ")}{" "}
                <strong> · {g.winner} won</strong>
              </span>
              <Button
                size="sm"
                onClick={() => {
                  select(i);
                  setTab("Match");
                }}
              >
                Scorecard
              </Button>
            </div>
          ))}
          {d.fixtures.map(([a, b], i) => (
            <p key={i}>
              {i + d.finished + 1} · {a} vs {b}
            </p>
          ))}
          {!d.champion && <p className="muted">Playoff pairings follow league results.</p>}
        </>
      )}
      {tab === "Awards" && (
        <>
          {!d.finished && <p>Rankings appear after the first match.</p>}
          <div className="season-grid">
            {Object.entries(d.awards).map(([title, [name, t, v]]) => (
              <div key={title} className="season-panel">
                <div className="eyebrow">{title}</div>
                <h3>{name}</h3>
                {t} · {v}
              </div>
            ))}
          </div>
          <Grid
            columns={["Player", "Team", "Runs", "Balls", "6s", "Wkts", "Overs", "Econ"]}
            rows={[...d.players]
              .sort((a, b) => b.runs - a.runs)
              .map((p) => [
                p.name,
                p.team,
                p.runs ?? 0,
                p.balls ?? 0,
                p.sixes ?? 0,
                p.wickets ?? 0,
                overs(p.legal || 0),
                p.legal ? ((6 * p.conceded) / p.legal).toFixed(2) : "–",
              ])}
          />
        </>
      )}
      {tab === "Squads" &&
        Object.entries(d.teams).map(([name, t]) => (
          <details key={name}>
            <summary>
              {name} · Team strength {t.strength.toFixed(2)}
            </summary>
            {t.xi.map(([id, n], i) => (
              <p key={id}>
                {i + 1}. {n} {id === t.captain ? "(C)" : ""} {id === t.keeper ? "(WK)" : ""}{" "}
                {t.fieldIds[i] !== id ? " · " + t.field[i] + " fields instead" : ""}
              </p>
            ))}
            <p className="muted">
              Overs · {t.overs.map((id, i) => i + 1 + " " + t.field[t.fieldIds.indexOf(id)]).join(" · ")}
            </p>
          </details>
        ))}
    </div>
  );
}
