const dialog = document.querySelector("#settings");
const input = document.querySelector("#url");
const statusLine = document.querySelector("#status");
const errorLine = document.querySelector("#error");
const saveButton = document.querySelector("#save");

async function refresh(openIfEmpty = false) {
  try {
    const response = await fetch("/destination");
    if (!response.ok) throw new Error("Could not read delivery settings.");
    const { url, status } = await response.json();
    statusLine.textContent = status;
    if (!dialog.open) input.value = url ?? "";
    if (openIfEmpty && !url && !dialog.open) dialog.showModal();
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
      headers: { "Content-Type": "application/json", "X-NVDA-Settings": "1" },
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
setInterval(refresh, 5000);
