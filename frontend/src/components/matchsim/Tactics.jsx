import { useState } from "react";
import { Button } from "../ui/Button";

export function Tactics({ xi, bench, initial, saving, submit }) {
  const [plan, setPlan] = useState(initial ?? {});
  const update = (patch) => setPlan((old) => ({ ...old, ...patch }));
  const overseas = xi.filter((p) => p.is_overseas).length;
  const keepers = xi.filter((p) => p.role === "WK");
  const options = (list) => list.map((p) => [p.room_player_id, p.name]);
  const impact = bench.find((p) => p.room_player_id === plan.impact);
  const attack = xi
    .map((p) => (impact && p.room_player_id === plan.replace ? impact : p))
    .filter((p) => p.eligible);
  const bowlers = xi.filter((p) => p.eligible).length;
  const warning =
    overseas > 4
      ? "Maximum four overseas players"
      : !keepers.length
        ? "Select a keeper"
        : bowlers < 5 || attack.length < 5
          ? "Both lineups need at least five bowling options"
          : impact && !plan.replace
            ? "Select the player to replace"
            : "";
  function select(label, key, items, placeholder) {
    return (
      <label>
        {label}
        <select
          value={plan[key] ?? ""}
          onChange={(e) => {
            const value = items.find(([v]) => String(v) === e.target.value)?.[0];
            update({
              [key]: value,
              ...(key === "impact"
                ? { replace: null, overs: null }
                : key === "replace"
                  ? { overs: null }
                  : {}),
            });
          }}
        >
          {placeholder && <option value="">{placeholder}</option>}
          {items.map(([id, name]) => (
            <option value={id} key={id}>
              {name}
            </option>
          ))}
        </select>
      </label>
    );
  }
  return (
    <section className="season">
      <h3 className="section-title">Season tactics</h3>
      <div className="season-grid">
        {select("Captain", "captain", options(xi), "Auto · No. 1")}
        {select("Keeper", "keeper", options(keepers), "Auto · first keeper")}
        {select("Win the toss", "toss", [
          ["chase", "Chase"],
          ["bat", "Bat first"],
        ])}
        {select("Batting", "batting", [
          ["balanced", "Balanced"],
          ["attack", "Attack"],
          ["protect", "Protect wickets"],
        ])}
        {select("Bowling", "bowling", [
          ["balanced", "Balanced"],
          ["attack", "Hunt wickets"],
          ["contain", "Contain runs"],
        ])}
        {select(
          "Impact player · bowling innings",
          "impact",
          options(bench.filter((p) => overseas < 4 || !p.is_overseas)),
          "No substitution",
        )}
        {impact &&
          select(
            "Bats instead",
            "replace",
            options(
              xi.filter(
                (p) =>
                  p.room_player_id !== (plan.captain || xi[0].room_player_id) &&
                  p.room_player_id !== (plan.keeper || keepers[0]?.room_player_id),
              ),
            ),
            "Choose batter",
          )}
      </div>
      <p className="muted">
        Your XI bats in this order. The optional substitute fields and bowls in place of one batter. This plan
        applies to the season.
      </p>
      <label>
        <input
          type="checkbox"
          checked={!!plan.overs}
          onChange={(e) =>
            update({
              overs: e.target.checked
                ? Array.from({ length: 20 }, (_, i) => attack[i % attack.length]?.room_player_id)
                : null,
            })
          }
        />{" "}
        Assign overs manually
      </label>
      {plan.overs ? (
        <div className="season-grid">
          {plan.overs.map((id, i) => (
            <label key={i}>
              Over {i + 1} · {i < 6 ? "Powerplay" : i < 15 ? "Middle" : "Death"}
              <select
                value={id}
                onChange={(e) =>
                  update({ overs: plan.overs.map((v, j) => (i === j ? Number(e.target.value) : v)) })
                }
              >
                {attack.map((p) => (
                  <option key={p.room_player_id} value={p.room_player_id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
      ) : (
        <span className="muted"> Automatic rotation · strongest death bowlers reserved first</span>
      )}
      {warning && <div className="field__error">{warning}</div>}
      <Button variant="live" disabled={!!warning} loading={saving} onClick={() => submit(plan)}>
        Lock in XI & tactics
      </Button>
    </section>
  );
}
