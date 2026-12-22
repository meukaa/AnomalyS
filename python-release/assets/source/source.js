export default function renderSource({data, parentElement, setTriggerValue}) {
  const entry = parentElement.querySelector(".source-entry");
  const dialog = entry.querySelector("[data-connection]");
  const form = dialog.querySelector("form");
  const feedback = dialog.querySelector("[data-error]");
  const submit = form.querySelector('button[type="submit"]');
  const password = form.elements.password;
  const toggle = form.querySelector("[data-password-toggle]");

  function setPasswordVisibility(visible) {
    password.type = visible ? "text" : "password";
    const label = visible ? "Скрыть пароль" : "Показать пароль";
    toggle.setAttribute("aria-label", label);
    toggle.title = label;
  }

  for (const [name, value] of Object.entries(data.fields)) {
    form.elements.namedItem(name).value = value;
  }
  feedback.textContent = data.error || "";
  feedback.hidden = !data.error;
  submit.disabled = false;
  submit.textContent = "Подключиться →";
  for (const row of entry.querySelectorAll("[data-source]")) {
    row.onclick = () => {
      row.setAttribute("aria-busy", "true");
      for (const option of entry.querySelectorAll(".row")) option.disabled = true;
      setTriggerValue("choose", row.dataset.source);
    };
  }
  setPasswordVisibility(false);
  if (data.error && !dialog.open) dialog.showModal();

  toggle.onclick = () => setPasswordVisibility(password.type === "password");
  entry.querySelector("[data-postgres]").onclick = () => dialog.showModal();
  dialog.querySelector(".close").onclick = () => dialog.close();
  dialog.onclose = () => {
    password.value = "";
    setPasswordVisibility(false);
    feedback.hidden = true;
  };
  form.onsubmit = event => {
    event.preventDefault();
    const settings = Object.fromEntries(new FormData(form));
    password.value = "";
    setPasswordVisibility(false);
    feedback.hidden = true;
    submit.disabled = true;
    submit.textContent = "Подключаемся…";
    setTriggerValue("connect", settings);
  };
}
