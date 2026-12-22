const escape = (value) => String(value ?? "").replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[char]);

function options(choices, selected, placeholder) {
  const values = [["", placeholder], ...choices.map((name) => [name, name])];
  return values.map(([value, name]) =>
    `<option value="${escape(value)}"${value === selected ? " selected" : ""}>${escape(name)}</option>`
  ).join("");
}

function columnRoles(table, previous) {
  const available = table.metrics.map(metric => metric.name);
  const defaults = table.metrics.filter(metric => !metric.auxiliary).map(metric => metric.name);
  const time = previous ? previous.time : table.timeColumns[0];
  return {
    time: table.timeColumns.includes(time) ? time : '',
    groups: (previous?.groups ?? previous?.group_columns ?? []).filter(name => table.groupColumns.includes(name)),
    metrics: previous ? previous.metrics.filter(name => available.includes(name)) : defaults,
  };
}

export default function renderSetup({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.setup-app');
  const {catalog, initial, postgres, storageScope, selection, database} = data;
  let schema, table, storageKey, roles;

  function selectTable(selectedSchema, selectedTable) {
    schema = selectedSchema;
    table = selectedTable;
    storageKey = JSON.stringify(["anomalys-setup", storageScope, schema.name, table.name]);
    let previous;
    try { previous = JSON.parse(sessionStorage.getItem(storageKey)); } catch {}
    if (!previous && initial?.table === table.name && initial.schema === schema.name) {
      previous = initial;
    }
    roles = columnRoles(table, previous);
  }

  if (postgres) {
    if (selection) selectTable(catalog.find(item => item.name === selection.schema), selection.table);
  } else {
    selectTable(catalog[0], catalog[0].tables[0]);
  }
  function save() {
    try { sessionStorage.setItem(storageKey, JSON.stringify(roles)); } catch {}
  }
  const canSubmit = () => Boolean(table?.rows.length && roles?.time && roles.metrics.length);

  function sourceTree() {
    if (postgres) {
      const current = table ? schema.name + "." + table.name : "Выбрать таблицу";
      return `<div class="source-tree">
        <div class="tree-db"><span class="connection-light"></span>${escape(database)}</div>
        <button type="button" class="pick-source" data-action="pick" aria-haspopup="dialog">
          <span>${escape(current)}</span><span aria-hidden="true">⌄</span>
        </button>
      </div>`;
    }
    return `
      <div class="source-tree">
        <div class="tree-db"><span class="connection-light"></span>Учебная база</div>
        <div class="tree-schema"><code class="schema-choice">${escape(schema.name)}</code>
          <div class="tree-selection"><code class="table-choice">${escape(table.name)}</code></div>
        </div>
      </div>`;
  }

  function catalogRows(query = "") {
    const terms = query.toLowerCase().trim().split(/\s+/);
    return catalog.map((item, schemaIndex) => {
      const rows = item.tables.map((candidate, tableIndex) => {
        const path = (item.name + "." + candidate.name).toLowerCase();
        if (!terms.every(term => path.includes(term))) return "";
        return `<button type="button" data-action="select" data-schema="${schemaIndex}" data-table="${tableIndex}"
          aria-pressed="${item === schema && candidate.name === table?.name}"><span aria-hidden="true">▦</span><code>${escape(candidate.name)}</code></button>`;
      }).join("");
      return rows ? `<section class="picker-group"><h3>${escape(item.name)}</h3>${rows}</section>` : "";
    }).join("") || "<p>Совпадений нет. Попробуй другое название.</p>";
  }

  function columnsPanel() {
    const groupLabel = roles.groups.join(" + ") || "Без группировки";
    const groupControl = table.fixedGroupColumns
      ? `<label>Группировка<select disabled><option>${escape(table.fixedGroupColumns.join(" + "))}</option></select></label>`
      : `<div class="group-role"><span>Группировка</span>
          <details class="group-picker">
            <summary aria-label="Столбцы группировки" data-group-summary>${escape(groupLabel)}</summary>
            <div class="group-options">${table.groupColumns.map(name =>
              `<label><input type="checkbox" data-group="${escape(name)}"${roles.groups.includes(name) ? " checked" : ""}>${escape(name)}</label>`
            ).join("") || "<p>Нет подходящих столбцов</p>"}</div>
          </details>
        </div>`;
    const metricRows = items => items.map(({name}) => `
      <label class="metric-row">
        <span>${escape(name)}</span>
        <input type="checkbox" data-metric="${escape(name)}"${roles.groups.includes(name) ? " disabled" : ""}${roles.metrics.includes(name) ? " checked" : ""}>
      </label>`).join("");
    const main = table.metrics.filter(item => !item.auxiliary);
    const extra = table.metrics.filter(item => item.auxiliary);
    const expanded = extra.some(item => roles.metrics.includes(item.name)) || !main.length;
    return `
      <div class="role-fields">
        <h2>Столбцы анализа</h2>
        <div class="role-selects">
          <label>Дата и время замера
            <select data-role="time">${options(table.timeColumns, roles.time, "Выбери столбец")}</select>
          </label>
          ${groupControl}
        </div>
        <fieldset class="metric-list"><legend>Показатели</legend><div class="metric-scroll">
          ${metricRows(main)}
          ${extra.length ? `<details class="auxiliary"${expanded ? " open" : ""}>
            <summary>Служебные поля для ручного выбора</summary>
            ${metricRows(extra)}
          </details>` : ""}
        </div></fieldset>
      </div>`;
  }

  function rolesPanel() {
    const unavailable = !table.rows.length ? "В таблице нет замеров."
      : !table.timeColumns.length ? "В таблице нужен столбец типа date, timestamp или timestamptz."
      : !table.metrics.length ? "В таблице нет числовых столбцов для анализа." : "";
    return `
      <section class="role-card">
        ${columnsPanel()}
        <footer class="role-footer">
          ${unavailable ? `<p>${unavailable}</p>` : ""}
          ${data.feedback?.error ? `<p class="setup-error" role="alert">${escape(data.feedback.error)}</p>` : ""}
          <button type="button" class="primary-button" data-action="dashboard"${canSubmit() ? "" : " disabled"}>
            Открыть дашборд <span aria-hidden="true">→</span>
          </button>
        </footer>
      </section>`;
  }

  if (data.panel === "roles") {
    root.innerHTML = table ? rolesPanel() : '<section class="role-card awaiting"><h2>Выбери таблицу для анализа</h2><p>Открой список таблиц в панели источника.</p></section>';
  } else {
    root.innerHTML = `${sourceTree()}
    ${postgres ? `<dialog class="catalog" aria-labelledby="catalog-title">
      <header class="catalog-head"><h2 id="catalog-title">Выбор таблицы</h2><button type="button" data-action="close" aria-label="Закрыть">×</button></header>
      <input type="search" class="finder" aria-label="Поиск по схеме или таблице" placeholder="Поиск по схеме или таблице">
      <div class="catalog-results">${catalogRows()}</div>
    </dialog>` : ""}`;
  }
  const controller = new AbortController();
  root.addEventListener("input", (event) => {
    if (!event.target.matches(".finder")) return;
    root.querySelector(".catalog-results").innerHTML = catalogRows(event.target.value);
  }, { signal: controller.signal });
  root.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-action]");
    if (!button || button.disabled) return;
    switch (button.dataset.action) {
      case "pick": {
        const dialog = root.querySelector(".catalog");
        dialog.showModal();
        dialog.querySelector(".finder").focus();
        break;
      }
      case "close":
        root.querySelector(".catalog").close();
        break;
      case "select": {
        const selectedSchema = catalog[Number(button.dataset.schema)];
        const selectedTable = selectedSchema.tables[Number(button.dataset.table)];
        root.querySelector(".catalog").close();
        const picker = root.querySelector('[data-action="pick"]');
        picker.disabled = true;
        picker.querySelector("span").textContent = "Загружаю предпросмотр…";
        setTriggerValue("select", {schema: selectedSchema.name, table: selectedTable.name});
        break;
      }
      case "dashboard":
        if (!canSubmit()) return;
        save();
        setTriggerValue("submit", {schema: schema.name, table: table.name, ...roles});
        break;
    }
  }, { signal: controller.signal });

  root.addEventListener("change", (event) => {
    const { dataset, value, checked } = event.target;
    if (!roles || !(dataset.role || dataset.metric || dataset.group)) return;
    if (dataset.role) roles[dataset.role] = value;
    if (dataset.metric) {
      const current = new Set(roles.metrics);
      if (checked) current.add(dataset.metric);
      else current.delete(dataset.metric);
      roles.metrics = table.metrics.map(({name}) => name).filter((name) => current.has(name));
    }
    if (dataset.group) {
      const current = new Set(roles.groups);
      if (checked) current.add(dataset.group);
      else current.delete(dataset.group);
      roles.groups = table.groupColumns.filter(name => current.has(name));
      roles.metrics = roles.metrics.filter(name => !current.has(name));
      root.querySelectorAll("[data-metric]").forEach(input => {
        input.disabled = current.has(input.dataset.metric);
        if (input.disabled) input.checked = false;
      });
      root.querySelector('[data-group-summary]').textContent = roles.groups.join(" + ") || "Без группировки";
    }
    save();
    root.querySelector(".setup-error")?.remove();
    root.querySelector('[data-action="dashboard"]').disabled = !canSubmit();
  }, { signal: controller.signal });

  return () => {
    controller.abort();
  };
}

