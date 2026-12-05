const fragment = new URLSearchParams(location.hash.slice(1));
if (fragment.has("settings")) {
  location.replace("/destination-demo" + location.hash);
} else {
  fetch("/ready")
    .then(response => response.json())
    .then(({ ready, model_version: model }) => {
      document.querySelector("#readiness").textContent = ready
        ? "Model ready: " + model
        : "The model is starting or unavailable.";
    })
    .catch(() => {
      document.querySelector("#readiness").textContent = "The service did not return a readiness response.";
    });
}
