import { apiRequest } from "./client";

// New Match Sim endpoints (REST only; the auction socket is unchanged).
const base = (code) => `/api/rooms/${encodeURIComponent(code.trim().toUpperCase())}/match-sim`;

export function getMatchSim(code, replay = null) {
  return apiRequest(base(code) + (replay == null ? "" : "?replay=" + replay));
}

/** Host-only: opens playing-XI selection for every team once the auction is over. */
export function startMatchSim(code) {
  return apiRequest(`${base(code)}/start?tournament=true`, { method: "POST" });
}

/** roomPlayerIds in batting order, No. 1 first. */
export function submitLineup(code, roomPlayerIds, tactics = {}) {
  return apiRequest(`${base(code)}/lineup`, {
    method: "PUT",
    body: JSON.stringify({ ...tactics, room_player_ids: roomPlayerIds }),
  });
}

export function controlSeason(code, action, expected_match) {
  return apiRequest(base(code) + "/control", {
    method: "POST",
    body: JSON.stringify({ action, expected_match }),
  });
}
