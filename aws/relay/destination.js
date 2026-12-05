const dialog = document.querySelector("#settings");
const input = document.querySelector("#url");
const statusLine = document.querySelector("#status");
const errorLine = document.querySelector("#error");
const saveButton = document.querySelector("#save");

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
window.addEventListener("hashchange", () => {
  access = readSettingsLink();
  refresh(true);
});

async function refresh(open = false) {
  try {
    const response = await fetch("/destination", { headers: access });
    if (!response.ok) throw new Error("Could not read delivery settings.");
    const { can_configure: canConfigure, url, status } = await response.json();
    statusLine.textContent = canConfigure ? status : "";
    document.querySelector("#settings-link-note").hidden = canConfigure;
    saveButton.disabled = !canConfigure;
    if (!dialog.open) input.value = url ?? "";
    if (open && !dialog.open) dialog.showModal();
  } catch (error) {
    statusLine.textContent = error.message;
  }
}

document.querySelector("#edit").onclick = () => dialog.showModal();
document.querySelector("#close").onclick = () => dialog.close();
dialog.querySelector("form").onsubmit = async (event) => {
  event.preventDefault();
  saveButton.disabled = true;
  errorLine.hidden = true;
  try {
    const response = await fetch("/destination", {
      method: "POST",
      headers: { "Content-Type": "application/json", ...access },
      body: JSON.stringify({ url: input.value }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    dialog.close();
    await refresh();
  } catch (error) {
    errorLine.textContent = error.message;
    errorLine.hidden = false;
  } finally {
    saveButton.disabled = false;
  }
};
refresh(true);
setInterval(() => refresh(), 5000);
