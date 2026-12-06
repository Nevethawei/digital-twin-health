"use strict";

const API = "";
const state = {
  patients: [],
  patientId: null,
  twin: null,
  explainChart: null,
  forecastChart: null,
  toastTimeout: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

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
  $("#simulationResults").classList.add("hidden");
  renderPatientList();
  renderProfile(activePatient());
  $("#welcomeState").classList.add("hidden");
  $("#dashboard").classList.remove("hidden");
  try {
    await Promise.all([refreshTwin(), refreshExplain(), refreshForecast(), refreshNotes()]);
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
  renderVitals(twin);
  $("#lastUpdated").textContent = `Updated ${new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(new Date())}`;
  fillLifestyleForm(twin.lifestyle);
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
      plugins: { legend: { display: false }, tooltip: { callbacks: { label: (context) => `Impact: ${Number(context.raw).toFixed(4)}` } } },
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
}

function bindRange(id, outputId, formatter) {
  const input = $(`#${id}`);
  const output = $(`#${outputId}`);
  const update = () => { output.textContent = formatter(Number(input.value)); };
  input.addEventListener("input", update);
  update();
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

  bindRange("simGlucose", "simGlucoseOutput", (value) => `${value > 0 ? "+" : ""}${value} mg/dL`);
  bindRange("simBp", "simBpOutput", (value) => `${value > 0 ? "+" : ""}${value} mmHg`);
  bindRange("simChol", "simCholOutput", (value) => `${value > 0 ? "+" : ""}${value} mg/dL`);
  bindRange("simBmi", "simBmiOutput", (value) => `${value > 0 ? "+" : ""}${value.toFixed(1)}`);
  bindRange("simStress", "simStressOutput", (value) => `${value > 0 ? "+" : ""}${value} points`);
  bindRange("simExerciseDays", "simExerciseOutput", (value) => `${value} ${value === 1 ? "day" : "days"}`);
  bindRange("simSleep", "simSleepOutput", (value) => `${value} hours`);

  $("#simulatorForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!state.patientId) return;
    const button = $("#runSimulation");
    setBusy(button, true, "Running…");
    $("#simulationResults").classList.add("hidden");
    try {
      const exerciseDays = Number($("#simExerciseDays").value);
      const payload = {
        glucose_delta: Number($("#simGlucose").value),
        bp_sys_delta: Number($("#simBp").value),
        cholesterol_delta: Number($("#simChol").value),
        bmi_delta: Number($("#simBmi").value),
        stress_delta: Number($("#simStress").value),
        exercise_days: exerciseDays,
        sleep_hours: Number($("#simSleep").value),
        smoking_change: $("#simQuitSmoking").checked ? "quit" : null,
        exercise_change: exerciseDays <= 1 ? "sedentary" : exerciseDays >= 5 ? "active" : "moderate",
        horizon_label: "Scenario",
      };
      const result = await api(`/api/patients/${state.patientId}/simulate`, { method: "POST", body: JSON.stringify(payload) });
      renderSimulation(result);
      showToast("Scenario simulation complete.");
    } catch (error) {
      reportError(error);
    } finally {
      setBusy(button, false);
    }
  });
}

function renderSimulation(result) {
  const container = $("#simulationResults");
  const names = [
    ["Diabetes", "diabetes_risk", "diabetes_risk_change"],
    ["Heart disease", "heart_disease_risk", "heart_disease_risk_change"],
    ["Stroke", "stroke_risk", "stroke_risk_change"],
  ];
  const rows = names.map(([name, riskKey, deltaKey]) => {
    const delta = Number(result.deltas[deltaKey]) || 0;
    const deltaClass = delta < 0 ? "change-good" : delta > 0 ? "change-bad" : "";
    const deltaText = `${delta > 0 ? "+" : ""}${(delta * 100).toFixed(1)}%`;
    return `<tr><td>${name}</td><td>${percent(result.baseline_risk[riskKey])}</td><td>${percent(result.simulated_risk[riskKey])}</td><td class="${deltaClass}">${deltaText}</td></tr>`;
  }).join("");
  const actions = (result.actions_applied || []).map((action) => `<span class="action-chip">${escapeText(action)}</span>`).join("");
  container.innerHTML = `
    <div class="card-title-row"><div><p class="eyebrow">SCENARIO RESULTS</p><h3>Before vs. after</h3></div><span class="status-badge status-neutral">Hypothetical</span></div>
    <p>Predicted probability change based on the selected scenario. These results do not change the patient record.</p>
    <div>${actions}</div>
    <div style="overflow-x:auto"><table class="comparison-table"><thead><tr><th>Disease risk</th><th>Before</th><th>After</th><th>Change</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  container.classList.remove("hidden");
}

function init() {
  $("#todayLabel").textContent = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }).format(new Date());
  bindEvents();
  loadPatients().catch(reportError);
}

init();
