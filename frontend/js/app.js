"use strict";

const API = "";
const state = {
  patients: [],
  patientId: null,
  twin: null,
  explainChart: null,
  forecastChart: null,
  twinTrajectoryChart: null,
  twinState: null,
  toastTimeout: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const TWIN_PARAMETERS = [
  { key: "age", label: "Age", type: "number", min: 0, max: 120, step: 1, unit: "years" },
  { key: "gender", label: "Gender", type: "select", options: [["female", "Female"], ["male", "Male"], ["other", "Other"]] },
  { key: "bmi", label: "BMI", type: "number", min: 0, step: 0.1, unit: "kg/m²" },
  { key: "glucose", label: "Glucose", type: "number", min: 0, step: 0.1, unit: "mg/dL" },
  { key: "bp_sys", label: "Systolic blood pressure", type: "number", min: 0, step: 1, unit: "mmHg" },
  { key: "bp_dia", label: "Diastolic blood pressure", type: "number", min: 0, step: 1, unit: "mmHg" },
  { key: "cholesterol", label: "Cholesterol", type: "number", min: 0, step: 0.1, unit: "mg/dL" },
  { key: "smoking", label: "Smoking", type: "select", options: [["never", "Never"], ["occasional", "Occasional"], ["regular", "Regular"]] },
  { key: "alcohol", label: "Alcohol", type: "select", options: [["never", "Never"], ["occasional", "Occasional"], ["regular", "Regular"]] },
  { key: "exercise", label: "Exercise", type: "select", options: [["sedentary", "Sedentary"], ["moderate", "Moderate"], ["active", "Active"]] },
  { key: "stress", label: "Stress", type: "number", min: 1, max: 10, step: 1, unit: "1–10" },
  { key: "family_history", label: "Family history", type: "checkbox" },
  { key: "heart_rate", label: "Heart rate", type: "number", min: 0, step: 1, unit: "bpm" },
  { key: "spo2", label: "Blood oxygen", type: "number", min: 0, max: 100, step: 0.1, unit: "%" },
];

function buildParameterFields(containerId, prefix) {
  const container = $(`#${containerId}`);
  container.replaceChildren();
  TWIN_PARAMETERS.forEach((parameter) => {
    const label = document.createElement("label");
    label.className = parameter.type === "checkbox" ? "parameter-checkbox" : "parameter-field";
    const title = document.createElement("span");
    title.textContent = parameter.label;
    const inputId = `${prefix}_${parameter.key}`;
    let input;
    if (parameter.type === "select") {
      input = document.createElement("select");
      parameter.options.forEach(([value, name]) => {
        const option = document.createElement("option");
        option.value = value;
        option.textContent = name;
        input.append(option);
      });
    } else {
      input = document.createElement("input");
      input.type = parameter.type;
      if (parameter.type === "number") {
        input.min = parameter.min;
        if (parameter.max != null) input.max = parameter.max;
        input.step = parameter.step;
      }
    }
    input.id = inputId;
    input.name = parameter.key;
    input.required = parameter.type !== "checkbox";
    if (parameter.type === "checkbox") {
      label.append(input, title);
    } else {
      if (parameter.unit) {
        const unit = document.createElement("small");
        unit.textContent = parameter.unit;
        label.append(title, unit, input);
      } else {
        label.append(title, input);
      }
    }
    container.append(label);
  });
}

function writeParameterFields(prefix, parameters = {}) {
  TWIN_PARAMETERS.forEach(({ key, type }) => {
    const input = $(`#${prefix}_${key}`);
    if (!input || parameters[key] == null) return;
    if (type === "checkbox") input.checked = Boolean(parameters[key]);
    else input.value = parameters[key];
  });
}

function readParameterFields(prefix) {
  return Object.fromEntries(TWIN_PARAMETERS.map(({ key, type }) => {
    const input = $(`#${prefix}_${key}`);
    return [key, type === "checkbox" ? input.checked : type === "number" ? Number(input.value) : input.value];
  }));
}

function riskLevelClass(level) {
  return `risk-level-${["low", "moderate", "elevated", "high"].includes(level) ? level : "unknown"}`;
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unknown date" : date.toLocaleString();
}

function signedPercentage(value) {
  const amount = Number(value) * 100;
  return `${amount > 0 ? "+" : ""}${amount.toFixed(1)} pp`;
}

async function api(path, options = {}) {
  const headers = { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers };
  const response = await fetch(`${API}${path}`, { ...options, headers });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const bodyText = await response.text();
      if (bodyText) {
        try {
          const body = JSON.parse(bodyText);
          message = body.detail || message;
        } catch (_) {
          message = bodyText;
        }
      }
    } catch (_) {
      // Keep the HTTP status message when the response body cannot be read.
    }
    throw new Error(message);
  }
  if (response.status === 204) return null;
  return response.json();
}

function showToast(message, type = "success") {
  const toast = $("#toast");
  if (!toast) return;
  toast.textContent = message;
  toast.classList.toggle("error", type === "error");
  toast.classList.add("visible");
  window.clearTimeout(state.toastTimeout);
  state.toastTimeout = window.setTimeout(() => toast.classList.remove("visible"), 3200);
}

function reportError(error) {
  console.error(error);
  showToast(error.message || "Something went wrong. Please try again.", "error");
}

function setBusy(button, busy, busyText = "Saving…") {
  if (!button) return;
  if (busy) {
    button.dataset.originalText = button.textContent;
    button.textContent = busyText;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.originalText || button.textContent;
    button.disabled = false;
    delete button.dataset.originalText;
  }
}

function escapeText(value) {
  return String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function initials(name) {
  return String(name || "?").trim().split(/\s+/).slice(0, 2).map((part) => part[0] || "").join("").toUpperCase() || "?";
}

function percent(value) {
  return `${Math.round((Number(value) || 0) * 100)}%`;
}

function riskLabel(value) {
  if (value < 0.3) return "Lower risk";
  if (value < 0.6) return "Moderate";
  return "Higher risk";
}

function riskClass(value) {
  if (value < 0.3) return "good";
  if (value < 0.6) return "moderate";
  return "high";
}

function activePatient() {
  return state.patients.find((patient) => patient.id === state.patientId) || null;
}

async function loadPatients(keepSelection = true) {
  state.patients = await api("/api/patients");
  $("#patientCount").textContent = state.patients.length;
  renderPatientList();

  if (keepSelection && state.patientId && state.patients.some((patient) => patient.id === state.patientId)) {
    await selectPatient(state.patientId);
  } else if (state.patients.length) {
    await selectPatient(state.patients[0].id);
  } else {
    state.patientId = null;
    $("#dashboard").classList.add("hidden");
    $("#welcomeState").classList.remove("hidden");
    renderPatientList();
    renderProfile(null);
    renderTwinIndex(null);
  }
}

function renderPatientList() {
  const filter = $("#patientSearch").value.trim().toLowerCase();
  const patients = state.patients.filter((patient) =>
    `${patient.name} ${patient.age} ${patient.gender}`.toLowerCase().includes(filter));
  const list = $("#patientList");
  list.replaceChildren();
  if (!patients.length) {
    const empty = document.createElement("p");
    empty.className = "empty-hint";
    empty.textContent = state.patients.length ? "No patients match your search." : "No patients yet. Register someone to start.";
    list.append(empty);
    return;
  }

  patients.forEach((patient) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `patient-row${patient.id === state.patientId ? " selected" : ""}`;
    button.setAttribute("aria-current", patient.id === state.patientId ? "true" : "false");
    const avatar = document.createElement("span");
    avatar.className = "avatar";
    avatar.textContent = initials(patient.name);
    const copy = document.createElement("span");
    copy.className = "patient-row-copy";
    const name = document.createElement("strong");
    name.textContent = patient.name;
    const meta = document.createElement("small");
    meta.textContent = `${patient.age} years · ${patient.gender}`;
    copy.append(name, meta);
    const dot = document.createElement("i");
    dot.className = "patient-row-status";
    button.append(avatar, copy, dot);
    button.addEventListener("click", () => selectPatient(patient.id).catch(reportError));
    list.append(button);
  });
}

function renderProfile(patient) {
  const placeholder = $(".profile-placeholder");
  const content = $("#profileContent");
  if (!patient) {
    placeholder.classList.remove("hidden");
    content.classList.add("hidden");
    return;
  }
  placeholder.classList.add("hidden");
  content.classList.remove("hidden");
  $("#profileAvatar").textContent = initials(patient.name);
  $("#profileName").textContent = patient.name;
  $("#profileMeta").textContent = `${patient.age} years · ${patient.gender}`;
  $("#profileConditions").textContent = patient.existing_conditions?.trim() || "None recorded";
}

function renderTwinIndex(twin) {
  const score = twin ? Number(twin.twin_health_index) : null;
  $("#twinIndexValue").textContent = score === null || !Number.isFinite(score) ? "—" : score.toFixed(1);
  $("#indexProgress").style.width = score === null ? "0%" : `${Math.max(0, Math.min(100, score))}%`;
  const badge = $("#healthStatus");
  badge.className = "status-badge";
  if (score === null) {
    badge.textContent = "Awaiting patient";
    badge.classList.add("status-neutral");
  } else if (score >= 80) {
    badge.textContent = "Healthy range";
    badge.classList.add("status-good");
  } else if (score >= 60) {
    badge.textContent = "Needs attention";
    badge.classList.add("status-moderate");
  } else {
    badge.textContent = "Clinical review";
    badge.classList.add("status-high");
  }
}

async function selectPatient(id) {
  state.patientId = Number(id);
  state.twin = null;
  state.twinState = null;
  $("#twinSimulationResults").classList.add("hidden");
  renderPatientList();
  renderProfile(activePatient());
  $("#twinStatePatientId").textContent = state.patientId;
  $("#simulationPatientId").textContent = `Patient ${state.patientId}`;
  $("#welcomeState").classList.add("hidden");
  $("#dashboard").classList.remove("hidden");
  try {
    await Promise.all([
      refreshTwin(),
      refreshTwinState().then(() => refreshTwinHistory()),
      refreshExplain(),
      refreshForecast(),
      refreshNotes(),
    ]);
  } catch (error) {
    reportError(error);
  }
}

async function refreshTwin() {
  if (!state.patientId) return;
  const [twin, summary] = await Promise.all([
    api(`/api/patients/${state.patientId}/digital-twin`),
    api(`/api/patients/${state.patientId}/summary`),
  ]);
  state.twin = twin;
  const patient = twin.patient;
  $("#pagePatientName").textContent = patient.name;
  $("#pagePatientMeta").textContent = `${patient.age} years · ${patient.gender}${patient.existing_conditions ? ` · ${patient.existing_conditions}` : ""}`;
  $("#summaryText").textContent = summary.summary;
  renderProfile(patient);
  renderTwinIndex(twin);
  renderRiskCards(twin.risk);
  renderRiskDrivers(twin.risk.feature_explanations);
  renderVitals(twin);
  $("#lastUpdated").textContent = `Updated ${new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date())}`;
  fillLifestyleForm(twin.lifestyle);
}

async function refreshTwinState() {
  if (!state.patientId) return;
  const twinState = await api(`/api/patients/${state.patientId}/twin-state`);
  state.twinState = twinState;
  $("#twinStatePatientId").textContent = twinState.patient_id;
  $("#simulationPatientId").textContent = `Patient ${twinState.patient_id}`;
  writeParameterFields("baseline", twinState.baseline);
  writeParameterFields("current", twinState.current);
  writeParameterFields("simulation", twinState.current);
  $("#twinStateUpdated").textContent = `Loaded saved state · ${formatDate(twinState.created_at)}`;
}

function renderTwinSimulation(result) {
  const container = $("#twinSimulationResults");
  const conditions = [
    ["Diabetes", "diabetes", "diabetes_risk"],
    ["Heart disease", "heart_disease", "heart_disease_risk"],
    ["Stroke", "stroke", "stroke_risk"],
  ];
  const rows = conditions.map(([name, levelKey, riskKey]) => {
    const before = Number(result.before[riskKey]) || 0;
    const after = Number(result.after[riskKey]) || 0;
    const delta = Number(result.probability_changes[riskKey]) || 0;
    const beforeLevel = result.before.risk_levels?.[levelKey] || "unknown";
    const afterLevel = result.after.risk_levels?.[levelKey] || "unknown";
    const deltaClass = delta < 0 ? "change-good" : delta > 0 ? "change-bad" : "";
    return `<tr>
      <td>${name}</td>
      <td>${percent(before)} <span class="risk-level-pill ${riskLevelClass(beforeLevel)}">${escapeText(beforeLevel)}</span></td>
      <td>${percent(after)} <span class="risk-level-pill ${riskLevelClass(afterLevel)}">${escapeText(afterLevel)}</span></td>
      <td class="${deltaClass}">${signedPercentage(delta)}</td>
    </tr>`;
  }).join("");
  const overrides = Object.entries(result.overrides || {}).map(([key, value]) =>
    `<span class="action-chip">${escapeText(key.replace(/_/g, " "))}: ${escapeText(value)}</span>`).join("");
  const targets = [
    ["diabetes", "Diabetes"],
    ["heart_disease", "Heart disease"],
    ["stroke", "Stroke"],
  ];
  const driverGroups = targets.map(([target, name]) => {
    const drivers = (result.feature_impact_changes?.[target] || []).slice(0, 3);
    const rows = drivers.map((driver) => {
      const directionClass = driver.impact_change > 0 ? "driver-positive" : driver.impact_change < 0 ? "driver-negative" : "";
      return `<li class="feature-driver-row">
        <span class="feature-driver-copy"><strong>${escapeText(driver.feature)}</strong><small>${signedPercentage(driver.before_impact)} → ${signedPercentage(driver.after_impact)}</small></span>
        <span class="feature-impact ${directionClass}">${signedPercentage(driver.impact_change)}</span>
      </li>`;
    }).join("");
    return `<article class="simulation-driver-group"><h4>${name}</h4><ul>${rows || '<li class="empty-hint">No material feature-impact change.</li>'}</ul></article>`;
  }).join("");
  container.innerHTML = `
    <div class="card-title-row"><div><p class="eyebrow">WHAT-IF RESULTS · ${escapeText(result.horizon_label)}</p><h3>Before vs. simulated</h3></div><span class="status-badge status-neutral">Hypothetical</span></div>
    <p>Changes are applied to a copy of the saved current state. The saved twin state and patient record are unchanged.</p>
    <div class="simulation-overrides">${overrides || '<span class="action-chip">No parameter changes</span>'}</div>
    <div class="comparison-table-wrap"><table class="comparison-table"><thead><tr><th>Disease</th><th>Before · risk</th><th>After · risk</th><th>Probability change</th></tr></thead><tbody>${rows}</tbody></table></div>
    <section class="simulation-drivers"><div class="drivers-heading"><div><p class="eyebrow">FEATURE-LEVEL EXPLANATION</p><h3>What drove the change?</h3></div><span>Contribution shift · percentage points</span></div><div class="simulation-driver-grid">${driverGroups}</div></section>`;
  container.classList.remove("hidden");
}

function renderStateHistory(snapshots) {
  const container = $("#twinStateHistory");
  container.replaceChildren();
  if (!snapshots.length) {
    const empty = document.createElement("p");
    empty.className = "empty-hint";
    empty.textContent = "No saved twin snapshots yet.";
    container.append(empty);
    return;
  }
  snapshots.forEach((snapshot) => {
    const item = document.createElement("article");
    item.className = "history-item";
    const date = document.createElement("time");
    date.textContent = formatDate(snapshot.created_at);
    const values = document.createElement("p");
    values.textContent = `Current: glucose ${snapshot.current.glucose} mg/dL · BP ${snapshot.current.bp_sys}/${snapshot.current.bp_dia} · BMI ${snapshot.current.bmi}`;
    const baseline = document.createElement("small");
    baseline.textContent = `Baseline: glucose ${snapshot.baseline.glucose} mg/dL · BP ${snapshot.baseline.bp_sys}/${snapshot.baseline.bp_dia} · BMI ${snapshot.baseline.bmi}`;
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "View full snapshot";
    const parameters = document.createElement("div");
    parameters.className = "history-state-details";
    parameters.innerHTML = ["Baseline", "Current"].map((kind) => {
      const stateValues = snapshot[kind.toLowerCase()];
      const list = TWIN_PARAMETERS.map(({ key, label }) => {
        const value = typeof stateValues[key] === "boolean" ? (stateValues[key] ? "Yes" : "No") : stateValues[key];
        return `<span><strong>${escapeText(label)}:</strong> ${escapeText(value)}</span>`;
      }).join("");
      return `<div><strong>${kind}</strong><p>${list}</p></div>`;
    }).join("");
    details.append(summary, parameters);
    item.append(date, values, baseline, details);
    container.append(item);
  });
}

function renderSimulationHistory(runs) {
  const container = $("#twinSimulationHistory");
  container.replaceChildren();
  if (!runs.length) {
    const empty = document.createElement("p");
    empty.className = "empty-hint";
    empty.textContent = "No what-if simulations have been run yet.";
    container.append(empty);
    return;
  }
  runs.forEach((run) => {
    const item = document.createElement("article");
    item.className = "history-item";
    const heading = document.createElement("div");
    heading.className = "history-item-heading";
    const title = document.createElement("strong");
    title.textContent = run.horizon_label || "What-if simulation";
    const date = document.createElement("time");
    date.textContent = formatDate(run.created_at);
    heading.append(title, date);
    const values = document.createElement("p");
    values.textContent = `After risk · Diabetes ${percent(run.after.diabetes_risk)} · Heart ${percent(run.after.heart_disease_risk)} · Stroke ${percent(run.after.stroke_risk)}`;
    const details = document.createElement("details");
    const summary = document.createElement("summary");
    summary.textContent = "View before/after comparison";
    const comparison = document.createElement("div");
    comparison.className = "history-run-details";
    const conditions = [
      ["Diabetes", "diabetes", "diabetes_risk"],
      ["Heart disease", "heart_disease", "heart_disease_risk"],
      ["Stroke", "stroke", "stroke_risk"],
    ];
    const rows = conditions.map(([name, levelKey, riskKey]) => {
      const beforeLevel = run.before.risk_levels?.[levelKey] || "unknown";
      const afterLevel = run.after.risk_levels?.[levelKey] || "unknown";
      return `<tr><td>${name}</td><td>${percent(run.before[riskKey])} · ${escapeText(beforeLevel)}</td><td>${percent(run.after[riskKey])} · ${escapeText(afterLevel)}</td><td>${signedPercentage(run.probability_changes[riskKey])}</td></tr>`;
    }).join("");
    const overrides = Object.entries(run.overrides || {}).map(([key, value]) =>
      `<span class="action-chip">${escapeText(key.replace(/_/g, " "))}: ${escapeText(value)}</span>`).join("");
    comparison.innerHTML = `<div class="history-override-list">${overrides || '<span class="action-chip">No parameter changes</span>'}</div><div class="comparison-table-wrap"><table class="comparison-table"><thead><tr><th>Disease</th><th>Before</th><th>After</th><th>Change</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    details.append(summary, comparison);
    item.append(heading, values, details);
    container.append(item);
  });
}

function renderTwinTrajectory(runs) {
  const canvas = $("#twinTrajectoryChart");
  const empty = $("#twinTrajectoryEmpty");
  if (state.twinTrajectoryChart) {
    state.twinTrajectoryChart.destroy();
    state.twinTrajectoryChart = null;
  }
  if (!runs.length) {
    canvas.classList.add("hidden");
    empty.classList.remove("hidden");
    return;
  }
  empty.classList.add("hidden");
  canvas.classList.remove("hidden");
  if (typeof Chart === "undefined") return;
  const orderedRuns = [...runs].sort((a, b) => new Date(a.created_at) - new Date(b.created_at));
  state.twinTrajectoryChart = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels: orderedRuns.map((run) => new Date(run.created_at).toLocaleDateString()),
      datasets: [
        { label: "Diabetes", data: orderedRuns.map((run) => run.after.diabetes_risk), borderColor: "#dba33b", backgroundColor: "#dba33b", pointRadius: 4, tension: .25 },
        { label: "Heart disease", data: orderedRuns.map((run) => run.after.heart_disease_risk), borderColor: "#df696c", backgroundColor: "#df696c", pointRadius: 4, tension: .25 },
        { label: "Stroke", data: orderedRuns.map((run) => run.after.stroke_risk), borderColor: "#658ce0", backgroundColor: "#658ce0", pointRadius: 4, tension: .25 },
      ],
    },
    options: {
      maintainAspectRatio: false,
      responsive: true,
      interaction: { intersect: false, mode: "index" },
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#8290a0", font: { size: 10 } }, border: { display: false } },
        y: { min: 0, max: 1, grid: { color: "#edf1f5" }, ticks: { color: "#8290a0", font: { size: 9 }, callback: (value) => `${Math.round(value * 100)}%` }, border: { display: false } },
      },
    },
  });
}

async function refreshTwinHistory() {
  if (!state.patientId) return;
  const [snapshots, runs] = await Promise.all([
    api(`/api/patients/${state.patientId}/twin-state/history`),
    api(`/api/patients/${state.patientId}/twin-simulations`),
  ]);
  renderStateHistory(snapshots);
  renderSimulationHistory(runs);
  renderTwinTrajectory(runs);
}

function renderRiskCards(risk) {
  [
    ["diabetes", risk.diabetes_risk],
    ["heart", risk.heart_disease_risk],
    ["stroke", risk.stroke_risk],
  ].forEach(([key, value]) => {
    const numeric = Math.max(0, Math.min(1, Number(value) || 0));
    $(`#${key}Value`).textContent = percent(numeric);
    $(`#${key}Bar`).style.width = `${numeric * 100}%`;
    $(`#${key}Caption`).innerHTML = `Predicted probability <span class="risk-level">${riskLabel(numeric)}</span>`;
  });
}

function renderRiskDrivers(explanations = {}) {
  const container = $("#riskDriverGrid");
  container.replaceChildren();
  const targets = [
    ["diabetes", "Diabetes"],
    ["heart_disease", "Heart disease"],
    ["stroke", "Stroke"],
  ];
  targets.forEach(([target, name]) => {
    const card = document.createElement("article");
    card.className = `risk-driver-card risk-driver-${target}`;
    const heading = document.createElement("h4");
    heading.textContent = name;
    const features = explanations?.[target] || [];
    const list = document.createElement("ul");
    features.slice(0, 3).forEach((feature) => {
      const item = document.createElement("li");
      item.className = "feature-driver-row";
      const copy = document.createElement("span");
      copy.className = "feature-driver-copy";
      const label = document.createElement("strong");
      label.textContent = feature.feature;
      const method = document.createElement("small");
      method.textContent = `${feature.method === "shap" ? "SHAP" : "Approx."} · value ${feature.patient_value}`;
      copy.append(label, method);
      const impact = document.createElement("span");
      impact.className = `feature-impact ${feature.impact > 0 ? "driver-positive" : feature.impact < 0 ? "driver-negative" : ""}`;
      impact.textContent = signedPercentage(feature.impact);
      item.append(copy, impact);
      list.append(item);
    });
    if (!features.length) {
      const empty = document.createElement("li");
      empty.className = "empty-hint";
      empty.textContent = "No feature explanation available.";
      list.append(empty);
    }
    card.append(heading, list);
    container.append(card);
  });
}

function renderVitals(twin) {
  const record = twin.latest_record || {};
  const wearable = twin.latest_wearable || {};
  $("#vitalGlucose").textContent = record.glucose ?? "—";
  $("#vitalBp").textContent = record.blood_pressure_sys != null ? `${record.blood_pressure_sys}/${record.blood_pressure_dia}` : "—";
  $("#vitalCholesterol").textContent = record.cholesterol ?? "—";
  $("#vitalBmi").textContent = record.bmi != null ? Number(record.bmi).toFixed(1) : "—";
  $("#wearableHeartRate").textContent = wearable.heart_rate != null ? `${wearable.heart_rate} bpm` : "—";
  $("#wearableSteps").textContent = wearable.steps != null ? Number(wearable.steps).toLocaleString() : "—";
  $("#wearableSleep").textContent = wearable.sleep_hours != null ? `${wearable.sleep_hours} hrs` : "—";
  $("#wearableSpo2").textContent = wearable.spo2 != null ? `${wearable.spo2}%` : "—";
  const form = $("#recordForm");
  ["glucose", "blood_pressure_sys", "blood_pressure_dia", "cholesterol", "bmi"].forEach((key) => {
    if (record[key] != null) form.elements[key].value = record[key];
  });
  const wearableForm = $("#wearableForm");
  ["heart_rate", "steps", "sleep_hours", "spo2"].forEach((key) => {
    if (wearable[key] != null) wearableForm.elements[key].value = wearable[key];
  });
}

function fillLifestyleForm(lifestyle = {}) {
  const form = $("#lifestyleForm");
  ["smoking", "alcohol", "exercise_level", "diet_quality", "stress_level"].forEach((key) => {
    if (lifestyle[key] != null) form.elements[key].value = lifestyle[key];
  });
}

async function refreshExplain() {
  if (!state.patientId || typeof Chart === "undefined") return;
  const target = $("#explainTarget").value;
  const response = await api(`/api/patients/${state.patientId}/explain?target=${encodeURIComponent(target)}`);
  const factors = response.top_factors || [];
  const context = $("#explainChart").getContext("2d");
  if (state.explainChart) state.explainChart.destroy();
  state.explainChart = new Chart(context, {
    type: "bar",
    data: {
      labels: factors.map((factor) => factor.feature),
      datasets: [{
        data: factors.map((factor) => factor.impact),
        backgroundColor: factors.map((factor) => factor.impact >= 0 ? "#df777b" : "#47b59a"),
        borderRadius: 4,
        barThickness: 19,
      }],
    },
    options: {
      indexAxis: "y",
      maintainAspectRatio: false,
      responsive: true,
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (context) => `${factors[context.dataIndex]?.direction === "increases_risk" ? "Increases" : "Decreases"} risk: ${signedPercentage(context.raw)}` } } },
      scales: {
        x: { grid: { color: "#edf1f5" }, ticks: { color: "#8290a0", font: { size: 10 } }, border: { display: false } },
        y: { grid: { display: false }, ticks: { color: "#596b80", font: { size: 10 } }, border: { display: false } },
      },
    },
  });
}

async function refreshForecast() {
  if (!state.patientId || typeof Chart === "undefined") return;
  const points = await api(`/api/patients/${state.patientId}/forecast`);
  const labels = points.map((point) => point.horizon);
  const index = points.map((point) =>
    1 - (point.diabetes_risk + point.heart_disease_risk + point.stroke_risk) / 3);
  const context = $("#forecastChart").getContext("2d");
  if (state.forecastChart) state.forecastChart.destroy();
  state.forecastChart = new Chart(context, {
    type: "line",
    data: {
      labels,
      datasets: [
        { label: "Diabetes", data: points.map((point) => point.diabetes_risk), borderColor: "#dba33b", backgroundColor: "#dba33b", pointRadius: 4, tension: .3, yAxisID: "risk" },
        { label: "Heart disease", data: points.map((point) => point.heart_disease_risk), borderColor: "#df696c", backgroundColor: "#df696c", pointRadius: 4, tension: .3, yAxisID: "risk" },
        { label: "Stroke", data: points.map((point) => point.stroke_risk), borderColor: "#658ce0", backgroundColor: "#658ce0", pointRadius: 4, tension: .3, yAxisID: "risk" },
        { label: "Twin Health Index", data: index, borderColor: "#299b83", backgroundColor: "#299b83", pointRadius: 4, borderDash: [5, 4], tension: .3, yAxisID: "index" },
      ],
    },
    options: {
      maintainAspectRatio: false,
      responsive: true,
      interaction: { intersect: false, mode: "index" },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (context) => `${context.dataset.label}: ${Math.round(context.raw * 100)}${context.dataset.yAxisID === "risk" ? "%" : " points"}` } },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: "#8290a0", font: { size: 10 } }, border: { display: false } },
        risk: { type: "linear", position: "left", min: 0, max: 1, grid: { color: "#edf1f5" }, ticks: { color: "#8290a0", font: { size: 9 }, callback: (value) => `${Math.round(value * 100)}%` }, border: { display: false } },
        index: { type: "linear", position: "right", min: 0, max: 1, grid: { drawOnChartArea: false }, ticks: { color: "#8290a0", font: { size: 9 }, callback: (value) => `${Math.round(value * 100)}` }, border: { display: false } },
      },
    },
  });
}

async function refreshNotes() {
  if (!state.patientId) return;
  const notes = await api(`/api/patients/${state.patientId}/notes`);
  const list = $("#notesList");
  list.replaceChildren();
  if (!notes.length) {
    const empty = document.createElement("p");
    empty.className = "empty-hint";
    empty.textContent = "No notes yet. Add a doctor note or check back after the patient shares an update.";
    list.append(empty);
    return;
  }
  notes.forEach((note) => {
    const article = document.createElement("article");
    article.className = "note-item";
    const heading = document.createElement("div");
    heading.className = "note-item-heading";
    const source = document.createElement("span");
    source.className = "note-source";
    const sourceLabel = String(note.source || "text").replace(/_/g, " ");
    source.textContent = note.source === "doctor" ? "Doctor note" : sourceLabel;
    const date = document.createElement("time");
    date.className = "note-date";
    const parsedDate = new Date(note.created_at);
    date.textContent = Number.isNaN(parsedDate.getTime()) ? "" : parsedDate.toLocaleString();
    heading.append(source, date);
    const content = document.createElement("p");
    content.textContent = note.content;
    article.append(heading, content);
    list.append(article);
  });
}

async function refreshPatientData() {
  await refreshTwin();
  await Promise.all([refreshExplain(), refreshForecast()]);
}

function setActiveTab(tabName) {
  $$(".dashboard-tab").forEach((tab) => {
    const active = tab.dataset.panel === tabName;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
  });
  $$(".tab-panel").forEach((panel) => panel.classList.toggle("hidden", panel.id !== `panel-${tabName}`));
  if (tabName === "explain") refreshExplain().catch(reportError);
  if (tabName === "forecast") refreshForecast().catch(reportError);
  if (tabName === "notes") refreshNotes().catch(reportError);
  if (tabName === "twin-history") refreshTwinHistory().catch(reportError);
}

function bindEvents() {
  $("#patientSearch").addEventListener("input", renderPatientList);
  $("#refreshPatients").addEventListener("click", () => loadPatients().catch(reportError));
  $("#openPatientModal").addEventListener("click", () => $("#patientDialog").showModal());
  $("#welcomeRegister").addEventListener("click", () => $("#patientDialog").showModal());
  $("#closePatientModal").addEventListener("click", () => $("#patientDialog").close());
  $("#cancelPatientModal").addEventListener("click", () => $("#patientDialog").close());
  $("#patientDialog").addEventListener("click", (event) => {
    if (event.target === $("#patientDialog")) $("#patientDialog").close();
  });

  $("#patientForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = $('button[type="submit"]', form);
    setBusy(button, true, "Creating…");
    try {
      const data = new FormData(form);
      const patient = await api("/api/patients", {
        method: "POST",
        body: JSON.stringify({
          name: data.get("name").trim(),
          age: Number(data.get("age")),
          gender: data.get("gender"),
          weight_kg: Number(data.get("weight_kg")),
          height_cm: Number(data.get("height_cm")),
          existing_conditions: data.get("existing_conditions").trim(),
        }),
      });
      form.reset();
      $("#patientDialog").close();
      state.patientId = patient.id;
      await loadPatients();
      showToast("Patient profile created.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $$(".dashboard-tab").forEach((tab) => tab.addEventListener("click", () => setActiveTab(tab.dataset.panel)));
  $$("[data-go-tab]").forEach((button) => button.addEventListener("click", () => setActiveTab(button.dataset.goTab)));
  $("#explainTarget").addEventListener("change", () => refreshExplain().catch(reportError));
  $("#refreshSummary").addEventListener("click", () => refreshTwin().catch(reportError));
  $("#loadTwinState").addEventListener("click", async (event) => {
    const button = event.currentTarget;
    setBusy(button, true, "Loading…");
    try {
      await refreshTwinState();
      showToast("Saved twin state loaded.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });
  $("#refreshTwinHistory").addEventListener("click", () => refreshTwinHistory().catch(reportError));

  $("#twinStateForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!state.patientId) return;
    const button = $("#saveTwinState");
    setBusy(button, true, "Saving…");
    try {
      const payload = {
        baseline: readParameterFields("baseline"),
        current: readParameterFields("current"),
      };
      const twinState = await api(`/api/patients/${state.patientId}/twin-state`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      state.twinState = twinState;
      writeParameterFields("simulation", twinState.current);
      $("#twinStateUpdated").textContent = `Saved snapshot · ${formatDate(twinState.created_at)}`;
      await refreshTwinHistory();
      showToast("Twin state snapshot saved.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $("#twinSimulationForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!state.patientId) return;
    const button = $("#runTwinSimulation");
    setBusy(button, true, "Running…");
    $("#twinSimulationResults").classList.add("hidden");
    try {
      if (!state.twinState) await refreshTwinState();
      const current = state.twinState.current;
      const simulated = readParameterFields("simulation");
      const overrides = Object.fromEntries(TWIN_PARAMETERS
        .filter(({ key }) => simulated[key] !== current[key])
        .map(({ key }) => [key, simulated[key]]));
      const horizonLabel = $("#twinSimulationForm").elements.horizon_label.value.trim() || "what-if";
      const result = await api(`/api/patients/${state.patientId}/twin-simulations`, {
        method: "POST",
        body: JSON.stringify({ overrides, horizon_label: horizonLabel }),
      });
      renderTwinSimulation(result);
      await refreshTwinHistory();
      showToast("What-if simulation complete. Saved state was not changed.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $("#recordForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = $('button[type="submit"]', form);
    setBusy(button, true);
    try {
      const data = new FormData(form);
      const payload = Object.fromEntries(["glucose", "blood_pressure_sys", "blood_pressure_dia", "cholesterol", "bmi", "insulin"].map((key) => [key, Number(data.get(key))]));
      await api(`/api/patients/${state.patientId}/records`, { method: "POST", body: JSON.stringify(payload) });
      await refreshPatientData();
      showToast("Health record saved and risk profile updated.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $("#wearableForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = $('button[type="submit"]', form);
    setBusy(button, true);
    try {
      const data = new FormData(form);
      const payload = {
        heart_rate: Number(data.get("heart_rate")),
        steps: Number(data.get("steps")),
        sleep_hours: Number(data.get("sleep_hours")),
        spo2: Number(data.get("spo2")),
        calories: Number(data.get("calories")),
      };
      await api(`/api/patients/${state.patientId}/wearable`, { method: "POST", body: JSON.stringify(payload) });
      await refreshPatientData();
      showToast("Wearable reading saved and risk profile updated.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $("#lifestyleForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const button = $('button[type="submit"]', form);
    setBusy(button, true);
    try {
      const data = new FormData(form);
      const payload = {
        smoking: data.get("smoking"),
        alcohol: data.get("alcohol"),
        exercise_level: data.get("exercise_level"),
        diet_quality: data.get("diet_quality"),
        stress_level: Number(data.get("stress_level")),
      };
      await api(`/api/patients/${state.patientId}/lifestyle`, { method: "PUT", body: JSON.stringify(payload) });
      await refreshPatientData();
      showToast("Lifestyle profile updated.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

  $("#noteForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const content = $("#noteContent").value.trim();
    if (!content) return;
    const button = $('button[type="submit"]', form);
    setBusy(button, true, "Adding…");
    try {
      await api(`/api/patients/${state.patientId}/notes`, {
        method: "POST",
        body: JSON.stringify({ source: "doctor", content }),
      });
      $("#noteContent").value = "";
      await refreshNotes();
      showToast("Doctor note added.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });

}

function init() {
  $("#todayLabel").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date());
  buildParameterFields("baselineParameterFields", "baseline");
  buildParameterFields("currentParameterFields", "current");
  buildParameterFields("simulationParameterFields", "simulation");
  bindEvents();
  loadPatients().catch(reportError);
}

init();
