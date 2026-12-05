const dialog = document.querySelector("#settings");
const input = document.querySelector("#url");
const statusLine = document.querySelector("#status");
const errorLine = document.querySelector("#error");
const saveButton = document.querySelector("#save");
const description = document.querySelector("#destination-description");
const hint = document.querySelector("#destination-hint");
const localKey = "nvda-demo-destination";

function readSettingsLink() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  if (fragment.has("settings")) {
    sessionStorage.setItem("nvda-destination-key", fragment.get("settings"));
    history.replaceState(null, "", location.pathname + location.search);
  }
  const key = sessionStorage.getItem("nvda-destination-key");
  return key ? { "X-NVDA-Settings": key } : {};
}

let access = readSettingsLink();
let canConfigure = false;
let busy = false;

window.addEventListener("hashchange", () => {
  access = readSettingsLink();
  refresh(true);
});

async function refresh(open = false) {
  try {
    const response = await fetch("/destination", { headers: access, credentials: "omit" });
    if (!response.ok) throw new Error("Could not read delivery settings.");
    const settings = await response.json();
    const modeChanged = canConfigure !== settings.can_configure;
    canConfigure = settings.can_configure;
    description.textContent = canConfigure
      ? "Send copies of accepted replay predictions and agent evidence to your API."
      : "Enter an API URL to send two sample POSTs from this browser.";
    hint.textContent = canConfigure
      ? "Use a public HTTPS URL reachable from EC2. Leave blank to pause forwarding."
      : "Your URL is saved in this browser. Allow this site's origin in your API's CORS settings.";
    saveButton.textContent = canConfigure ? "Save destination" : "Send test POSTs";
    saveButton.disabled = busy;
    if (canConfigure) statusLine.textContent = settings.status;
    if (!dialog.open || modeChanged) input.value = canConfigure ? settings.url ?? "" : localStorage.getItem(localKey) ?? "";
    if (open && !dialog.open) dialog.showModal();
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

async function sendDemo(value) {
  const base = new URL(value);
  if (base.protocol !== "https:" || base.username || base.password || base.search || base.hash) {
    throw new Error("Enter an HTTPS base URL without credentials, a query string or a fragment.");
  }
  const prefix = base.toString().replace(/\/+$/, "");
  localStorage.setItem(localKey, prefix);
  const id = crypto.randomUUID();
  const demo = { schema_version: "1.0", roll_no: "DEMO", session_id: "public-demo", event_id: id,
    model_version: "public-demo" };
  const placeholderDigest = "0".repeat(64);
  const messages = [
    ["predictions", { ...demo, symbol: "NVDA", as_of: "2025-01-02", target_date: "2025-01-03",
      status: "PREDICTED", direction: "UP", probability_up: 0.55, model_sha256: placeholderDigest,
      trained_through: "2024-12-31", data_sha256: placeholderDigest, drift_detected: false, reason_code: "OK" }],
    ["agent-events", { ...demo, evidence_id: crypto.randomUUID(), timestamp_utc: new Date().toISOString(),
      action: "DRIFT_CHECK", outcome: "CLEAR", details: { source: "public-demo" } }],
  ];
  const outcomes = await Promise.all(messages.map(async ([path, payload]) => {
    try {
      const response = await fetch(prefix + "/v1/" + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        credentials: "omit",
        redirect: "error",
        signal: AbortSignal.timeout(8000),
      });
      return { path, ok: response.ok, detail: "HTTP " + response.status };
    } catch {
      return { path, ok: false, detail: "no readable response. Check HTTPS and CORS" };
    }
  }));
  const summary = outcomes.map(({ path, detail }) => "/v1/" + path + " returned " + detail).join(". ") + ".";
  if (outcomes.some(({ ok }) => !ok)) throw new Error(summary);
  statusLine.textContent = "Both sample POSTs succeeded. " + summary;
}

document.querySelector("#edit").onclick = () => dialog.showModal();
document.querySelector("#close").onclick = () => dialog.close();
dialog.querySelector("form").onsubmit = async (event) => {
  event.preventDefault();
  if (busy) return;
  busy = true;
  saveButton.disabled = true;
  errorLine.hidden = true;
  try {
    if (canConfigure) {
      const response = await fetch("/destination", {
        method: "POST",
        headers: { "Content-Type": "application/json", ...access },
        credentials: "omit",
        body: JSON.stringify({ url: input.value }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error);
      await refresh();
    } else {
      await sendDemo(input.value.trim());
    }
    dialog.close();
  } catch (error) {
    errorLine.textContent = error.message;
    errorLine.hidden = false;
  } finally {
    busy = false;
    saveButton.disabled = false;
  }
};
refresh(true);
setInterval(() => { if (canConfigure) refresh(); }, 5000);
