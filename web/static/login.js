const form = document.getElementById("login");
const errorBox = document.getElementById("error");
const codeField = document.getElementById("code-field");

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
      body: JSON.stringify({ username, password, code: codeField.hidden ? undefined : form.code.value }),
    });
    if (res.ok) {
      location.href = "/app";
      return;
    }
    const data = await res.json().catch(() => ({}));
    errorBox.textContent = data.error || "Sign-in failed.";
    if (data.need_code) {  // the password was right: ask for the code from the authenticator app
      const first = codeField.hidden;
      codeField.hidden = false;
      form.code.value = "";
      if (first) errorBox.textContent = "Enter the 6-digit code from your authenticator app.";
      errorBox.className = first ? "alert info" : "alert error";
      errorBox.hidden = false;
      form.code.focus();
      button.disabled = false;
      return;
    }
  } catch {
    errorBox.textContent = "Cannot reach the server.";
  }
  errorBox.className = "alert error";
  errorBox.hidden = false;
  codeField.hidden = true;
  form.password.value = "";
  form.password.focus();
  button.disabled = false;
});
