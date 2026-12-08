const form = document.getElementById("login");
const errorBox = document.getElementById("error");

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  const username = form.username.value.trim();
  const password = form.password.value;
  errorBox.hidden = true;
  if (!username || !password) {
    errorBox.textContent = "Enter your username and password.";
    errorBox.hidden = false;
    return;
  }
  button.disabled = true;
  try {
    const res = await fetch("/api/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    if (res.ok) {
      location.href = "/app";
      return;
    }
    const data = await res.json().catch(() => ({}));
    errorBox.textContent = data.error || "Sign-in failed.";
  } catch {
    errorBox.textContent = "Cannot reach the server.";
  }
  errorBox.hidden = false;
  form.password.value = "";
  form.password.focus();
  button.disabled = false;
});
