"use strict";

const example = document.querySelector("#example");
const mode = document.querySelector("#mode");
const controls = document.querySelector("#controls");
const button = controls.querySelector("button");
const prompt = document.querySelector("#prompt");
const route = document.querySelector("#route");
const answer = document.querySelector("#answer");
const result = document.querySelector("#result");
const scores = document.querySelector("#scores");
const labels = { auto: "Automatic", fast: "Always fast", strong: "Always strong" };
const reasons = {
  explicit_profile: "You selected this model",
  general_or_reasoning_task: "The task calls for reasoning or general knowledge",
  short_extraction_or_classification: "This is a short extraction or classification task",
  fallback_after_upstream_error: "The original model failed before sending text",
  prompt_exceeds_fast_limit: "The request exceeds the fast route’s length limit",
};

function resetDisplay(data) {
  prompt.textContent = data.cases[example.value].prompt;
  route.textContent = "Press Replay response to start.";
  answer.textContent = "";
  result.textContent = "";
}

async function play(data) {
  const selected = data.cases[example.value];
  const record = selected.modes[mode.value];
  resetDisplay(data);
  route.textContent = "Waiting for the recorded first chunk…";
  const started = performance.now();
  for (const event of record.trace) {
    const delay = Math.max(0, event.at_ms - (performance.now() - started));
    await new Promise(resolve => setTimeout(resolve, delay));
    if (event.type === "route") {
      route.textContent = event.model + ". " + reasons[event.reason] + ".";
    }
    if (event.type === "chunk") {
      answer.textContent += event.text;
    }
  }
  const grade = record.passed ? "Matched expected answer" : "Missed expected answer";
  result.textContent = record.error
    ? "The recorded stream ended with " + record.error + "."
    : grade + " (" + selected.expected + "). First text in " + record.first_text_ms + " ms.";
}

async function setup() {
  const response = await fetch("replay.json");
  if (!response.ok) throw new Error("Replay data could not be loaded");
  const data = await response.json();
  for (const key of ["auto", "strong", "fast"]) {
    const score = data.summary[key];
    const row = scores.insertRow();
    const heading = document.createElement("th");
    heading.scope = "row";
    heading.textContent = labels[key];
    row.appendChild(heading);
    row.insertCell().textContent = score.pass_rate_percent + "%";
    row.insertCell().textContent = score.p95_first_text_ms + " ms";
    row.insertCell().textContent = score.strong_responses + " / " + score.requests;
  }
  example.addEventListener("change", () => resetDisplay(data));
  mode.addEventListener("change", () => resetDisplay(data));
  controls.addEventListener("submit", async event => {
    event.preventDefault();
    example.disabled = mode.disabled = button.disabled = true;
    try {
      await play(data);
    } finally {
      example.disabled = mode.disabled = button.disabled = false;
    }
  });
  resetDisplay(data);
  button.disabled = false;
}

setup().catch(() => { route.textContent = "The recorded requests are temporarily unavailable."; });
