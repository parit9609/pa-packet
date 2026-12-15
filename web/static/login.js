const form = document.getElementById("login");
const errorBox = document.getElementById("error");
const codeField = document.getElementById("code-field");
const button = form.querySelector("button[type=submit]");
const reveal = document.getElementById("reveal");

reveal.addEventListener("click", () => {
  const shown = form.password.type === "text";
  form.password.type = shown ? "password" : "text";
  reveal.setAttribute("aria-pressed", String(!shown));
  reveal.setAttribute("aria-label", shown ? "Show password" : "Hide password");
});

function say(kind, text) {
  errorBox.className = `alert ${kind}`;
  errorBox.textContent = text;
  errorBox.hidden = false;
}

function busy(on) {
  button.disabled = on;
  button.textContent = on ? "Signing in…" : "Sign in";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const username = form.username.value.trim();
  const password = form.password.value;
  errorBox.hidden = true;
  if (!username || !password) {
    say("error", "Enter your username and password.");
    (username ? form.password : form.username).focus();
    return;
  }
  busy(true);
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
    if (data.need_code) {  // the password was right: ask for the code from the authenticator app
      const first = codeField.hidden;
      codeField.hidden = false;
      form.code.value = "";
      say(first ? "info" : "error", first ? "Enter the 6-digit code from your authenticator app." : data.error || "That code did not work.");
      form.code.focus();
      busy(false);
      return;
    }
    say("error", data.error || "Sign-in failed. Try again.");
  } catch {
    say("error", "Cannot reach Chartproof. Check your connection, then try again.");
  }
  codeField.hidden = true;
  form.password.value = "";
  form.password.focus();
  busy(false);
});
