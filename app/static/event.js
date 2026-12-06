/* Event workspace: activities, forecasts, plans and comparisons. */

const $ = id => document.getElementById(id);

const eventId = queryParam("event_id") || lastEvent();
const eventPath = "/events/" + encodeURIComponent(eventId);

let currentEvent = null;
let activities = [];
let plans = [];
let members = [];
let currentUser = null;
let snapshot = null;
let editingActivity = null;

const activityForm = $("activity-form");
const planForm = $("plan-form");
const comparisonForm = $("comparison-form");

/* Shared workspace helpers. */

function element(tag, text, className) {
  const node = document.createElement(tag);

  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;

  return node;
}

function action(text, handler, className = "secondary") {
  const button = element("button", text, className);

  button.type = "button";

  button.onclick = async function () {
    button.disabled = true;

    try {
      await handler();
    } finally {
      button.disabled = false;
    }
  };

  return button;
}

function canEdit() {
  return ["editor", "organiser"].includes(currentEvent.role);
}

function canEditActivity(activity) {
  return canEdit() || (
    currentEvent.role === "lead" &&
    currentUser &&
    activity.lead_user_id === currentUser.id
  );
}

async function request(method, path, body, messageId) {
  const result = await api(method, path, body);

  if (handleUnauthorized(result)) return null;

  if (!result.ok) {
    showMessage($(messageId), errorText(result), "error");
    return null;
  }

  return result;
}

async function removeResource(path, messageId, reload) {
  if (!window.confirm("Are you sure you want to delete this?")) {
    return;
  }

  const result = await request(
    "DELETE", path, undefined, messageId
  );

  if (result) {
    showMessage($(messageId), "Deleted successfully.", "ok");
    await reload();
  }
}

/* Event details and permissions. */

async function initialize() {
  if (!requireLogin()) return;

  setupNav();

  if (!eventId) {
    window.location.href = "events.html";
    return;
  }

  const result = await request(
    "GET", eventPath, undefined, "page-message"
  );

  if (!result) return;

  currentEvent = result.data;
  rememberEvent(eventId);

  $("event-title").textContent = currentEvent.title;

  $("event-details").textContent =
    currentEvent.event_date + " | " +
    currentEvent.venue_name + " | " +
    currentEvent.timezone;

  $("event-role").textContent =
    "Your role: " + currentEvent.role;

  $("members-link").href =
    "members.html?event_id=" + encodeURIComponent(eventId);

  $("decisions-link").href =
    "decisions.html?event_id=" + encodeURIComponent(eventId);

  const me = await api("GET", "/users/me");

  if (handleUnauthorized(me)) return;

  if (me.ok) currentUser = me.data;

  activityForm.hidden = !canEdit();
  planForm.hidden = !canEdit();
  comparisonForm.hidden = !canEdit();
  $("refresh-weather").hidden = !canEdit();

  $("workspace").hidden = false;

  await loadMembers();
  await loadActivities();

  await Promise.all([
    loadWeather(),
    loadPlans(),
    loadComparisons()
  ]);
}

/* Activity management. */

async function loadMembers() {
  const result = await request(
    "GET",
    eventPath + "/members",
    undefined,
    "activity-message"
  );

  if (!result) return;

  members = result.data;

  const select = activityForm.elements.lead_user_id;

  select.replaceChildren(new Option("Unassigned", ""));

  members.forEach(member => {
    select.appendChild(new Option(
      member.display_name || member.email || member.user_id,
      member.user_id
    ));
  });
}

async function loadActivities() {
  const result = await request(
    "GET",
    eventPath + "/activities",
    undefined,
    "activity-message"
  );

  if (!result) return;

  activities = result.data;

  renderActivities();
}

function renderActivities() {
  const container = $("activity-list");

  container.replaceChildren();

  if (!activities.length) {
    container.appendChild(element("p", "No activities yet."));
  }

  activities.forEach(activity => {
    const card = element("article", undefined, "workspace-card");

    card.append(
      element("h3", activity.title),
      element(
        "p",
        activity.start_time + " | " +
        activity.duration_minutes + " minutes"
      ),
      element("p", activity.outdoor ? "Outdoor" : "Indoor")
    );

    if (activity.outdoor) {
      card.append(
        element("p", "Rain limit: " + activity.max_precip_prob + "%"),
        element("p", "Wind limit: " + activity.max_wind_kmh + " km/h")
      );
    }

    card.appendChild(element(
      "p",
      "Fallback: " + (activity.fallback_title || "None")
    ));

    const lead = members.find(
      member => member.user_id === activity.lead_user_id
    );

    card.appendChild(element(
      "p",
      "Lead: " + (
        lead
          ? lead.display_name || lead.email || lead.user_id
          : "Unassigned"
      )
    ));

    if (activity.notes) {
      card.appendChild(element("p", activity.notes));
    }

    const buttons = element("div", undefined, "card-actions");

    if (canEditActivity(activity)) {
      buttons.appendChild(action(
        "Edit",
        () => editActivity(activity)
      ));
    }

    if (canEdit()) {
      buttons.appendChild(action(
        "Delete",
        async () => removeResource(
          "/activities/" + activity.id,
          "activity-message",
          async () => {
            await loadActivities();
            await loadPlans();
          }
        ),
        "danger"
      ));
    }

    card.appendChild(buttons);
    container.appendChild(card);
  });
}

function editActivity(activity) {
  editingActivity = activity.id;

  activityForm.hidden = false;

  $("activity-form-title").textContent = "Edit activity";
  $("activity-submit").textContent = "Save changes";
  $("cancel-activity").hidden = false;

  const fields = activityForm.elements;

  fields.title.value = activity.title;
  fields.start_time.value = activity.start_time;
  fields.duration_minutes.value = activity.duration_minutes;
  fields.outdoor.checked = activity.outdoor;
  fields.max_precip_prob.value = activity.max_precip_prob;
  fields.max_wind_kmh.value = activity.max_wind_kmh;
  fields.lead_user_id.value = activity.lead_user_id || "";
  fields.fallback_title.value = activity.fallback_title || "";
  fields.fallback_duration_minutes.value =
    activity.fallback_duration_minutes || "";
  fields.notes.value = activity.notes || "";

  ["start_time", "outdoor", "lead_user_id"].forEach(name => {
    fields[name].disabled = !canEdit();
  });

  activityForm.scrollIntoView({ block: "start" });
}

function resetActivityForm() {
  editingActivity = null;

  activityForm.reset();

  activityForm.hidden = !canEdit();

  $("activity-form-title").textContent = "Add an activity";
  $("activity-submit").textContent = "Add activity";
  $("cancel-activity").hidden = true;

  ["start_time", "outdoor", "lead_user_id"].forEach(name => {
    activityForm.elements[name].disabled = false;
  });
}

$("cancel-activity").onclick = resetActivityForm;

activityForm.onsubmit = async function (event) {
  event.preventDefault();

  const fields = activityForm.elements;

  const body = {
    title: fields.title.value.trim(),
    duration_minutes: Number(fields.duration_minutes.value),
    max_precip_prob: Number(fields.max_precip_prob.value),
    max_wind_kmh: Number(fields.max_wind_kmh.value),
    fallback_title: fields.fallback_title.value.trim() || null,
    fallback_duration_minutes:
      fields.fallback_duration_minutes.value
        ? Number(fields.fallback_duration_minutes.value)
        : null,
    notes: fields.notes.value.trim() || null
  };

  if (canEdit()) {
    body.start_time = fields.start_time.value;
    body.outdoor = fields.outdoor.checked;
    body.lead_user_id = fields.lead_user_id.value || null;
  }

  const path = editingActivity
    ? "/activities/" + editingActivity
    : eventPath + "/activities";

  const method = editingActivity ? "PATCH" : "POST";

  $("activity-submit").disabled = true;

  try {
    const result = await request(
      method, path, body, "activity-message"
    );

    if (result) {
      showMessage(
        $("activity-message"),
        "Activity saved successfully.",
        "ok"
      );

      resetActivityForm();

      await loadActivities();
      await loadPlans();
    }
  } finally {
    $("activity-submit").disabled = false;
  }
};

/* Weather snapshots and provider failure handling. */

async function loadWeather() {
  const result = await api("GET", eventPath + "/weather");

  if (handleUnauthorized(result)) return;

  if (result.status === 404) {
    snapshot = null;

    $("forecast-strip").replaceChildren();

    $("forecast-info").textContent =
      "No saved forecast. Fetch a live forecast first.";

    return;
  }

  if (!result.ok) {
    showMessage($("weather-message"), errorText(result), "error");
    return;
  }

  snapshot = result.data;

  renderWeather();
}

function renderWeather() {
  const strip = $("forecast-strip");

  strip.replaceChildren();

  const expired = new Date(snapshot.expires_at) <= new Date();

  $("forecast-info").textContent =
    "Source: " + snapshot.source +
    " | Fetched: " +
    new Date(snapshot.fetched_at).toLocaleString() +
    " | " + (expired ? "Expired forecast" : "Within cache lifetime");

  const hourly = snapshot.hourly;

  hourly.time.forEach((timestamp, index) => {
    const card = element("div", undefined, "forecast-hour");

    card.append(
      element("h3", timestamp.split("T")[1]),
      element("p", "Rain: " + hourly.precipitation_probability[index] + "%"),
      element("p", "Wind: " + hourly.wind_speed_10m[index] + " km/h"),
      element("p", "Temp: " + hourly.temperature_2m[index] + " °C")
    );

    strip.appendChild(card);
  });
}

$("refresh-weather").onclick = async function () {
  const button = $("refresh-weather");

  button.disabled = true;

  showMessage($("weather-message"), "Fetching live forecast...", "");

  try {
    const result = await api(
      "POST", eventPath + "/weather/refresh"
    );

    if (handleUnauthorized(result)) return;

    if (!result.ok) {
      let message = errorText(result);

      if (result.data && result.data.cached_snapshot_id) {
        message += ". Showing the previously saved forecast.";

        await loadWeather();
      }

      showMessage($("weather-message"), message, "error");
      return;
    }

    snapshot = result.data;

    renderWeather();

    showMessage(
      $("weather-message"),
      "Live forecast saved successfully.",
      "ok"
    );

  } finally {
    button.disabled = false;
  }
};

/* Plan and plan-item management. */

async function loadPlans() {
  const result = await request(
    "GET",
    eventPath + "/plans",
    undefined,
    "plan-message"
  );

  if (!result) return;

  const details = await Promise.all(
    result.data.map(plan => request(
      "GET",
      "/plans/" + plan.id,
      undefined,
      "plan-message"
    ))
  );

  plans = details.filter(Boolean).map(result => result.data);

  renderPlans();
  renderComparisonOptions();
}

function renderPlans() {
  const container = $("plan-list");

  container.replaceChildren();

  if (!plans.length) {
    container.appendChild(element("p", "No plans created yet."));
  }

  plans.forEach(plan => {
    const card = element("article", undefined, "workspace-card");

    card.appendChild(element("h3", plan.label));

    const items = plan.items || [];

    if (!items.length) {
      card.appendChild(element("p", "This plan has no activities."));
    }

    items.forEach(item => {
      const activity = activities.find(
        activity => activity.id === item.activity_id
      );

      if (!activity) return;

      const row = element("div", undefined, "plan-item");

      row.appendChild(element(
        "strong",
        item.start_time + " — " +
        (item.use_fallback
          ? activity.fallback_title
          : activity.title)
      ));

      row.appendChild(element(
        "p",
        item.use_fallback ? "Indoor fallback" : "Original activity"
      ));

      if (canEdit()) {
        row.appendChild(buildItemEditor(plan, item, activity));

        row.appendChild(action(
          "Remove activity",
          () => removeResource(
            "/plans/" + plan.id + "/items/" + item.id,
            "plan-message",
            loadPlans
          ),
          "danger"
        ));
      }

      card.appendChild(row);
    });

    if (canEdit()) {
      card.appendChild(buildItemForm(plan));

      const buttons = element("div", undefined, "card-actions");

      buttons.append(
        action("Rename plan", async () => {
          const label = window.prompt("Plan name", plan.label);

          if (!label || !label.trim()) return;

          const result = await request(
            "PATCH",
            "/plans/" + plan.id,
            { label: label.trim() },
            "plan-message"
          );

          if (result) await loadPlans();
        }),

        action(
          "Delete plan",
          () => removeResource(
            "/plans/" + plan.id,
            "plan-message",
            loadPlans
          ),
          "danger"
        )
      );

      card.appendChild(buttons);
    }

    container.appendChild(card);
  });
}

function labelled(text, input) {
  const label = element("label", text);

  label.appendChild(input);

  return label;
}

function buildItemForm(plan) {
  const form = element("form", undefined, "stack");

  const select = document.createElement("select");
  const time = document.createElement("input");
  const fallback = document.createElement("input");

  time.type = "time";
  time.required = true;

  fallback.type = "checkbox";

  const used = new Set(
    (plan.items || []).map(item => item.activity_id)
  );

  const available = activities.filter(
    activity => !used.has(activity.id)
  );

  if (!available.length) {
    return element("p", "No additional activities available.", "hint");
  }

  available.forEach(activity => {
    select.appendChild(new Option(activity.title, activity.id));
  });

  function updateSelection() {
    const activity = available.find(
      activity => activity.id === select.value
    );

    time.value = activity.start_time;
    fallback.checked = false;
    fallback.disabled = !activity.fallback_title;
  }

  select.onchange = updateSelection;

  updateSelection();

  const button = element("button", "Add to plan");

  button.type = "submit";

  form.append(
    labelled("Activity", select),
    labelled("Scheduled start time", time),
    labelled("Use indoor fallback", fallback),
    button
  );

  form.onsubmit = async function (event) {
    event.preventDefault();

    button.disabled = true;

    try {
      const result = await request(
        "POST",
        "/plans/" + plan.id + "/items",
        {
          activity_id: select.value,
          start_time: time.value,
          use_fallback: fallback.checked
        },
        "plan-message"
      );

      if (result) await loadPlans();

    } finally {
      button.disabled = false;
    }
  };

  return form;
}

function buildItemEditor(plan, item, activity) {
  const form = element("form", undefined, "stack");

  const time = document.createElement("input");
  const fallback = document.createElement("input");

  time.type = "time";
  time.value = item.start_time;
  time.required = true;

  fallback.type = "checkbox";
  fallback.checked = item.use_fallback;
  fallback.disabled = !activity.fallback_title;

  const button = element("button", "Update activity");

  button.type = "submit";

  form.append(
    labelled("Scheduled time", time),
    labelled("Use indoor fallback", fallback),
    button
  );

  form.onsubmit = async function (event) {
    event.preventDefault();

    button.disabled = true;

    try {
      const result = await request(
        "PATCH",
        "/plans/" + plan.id + "/items/" + item.id,
        {
          start_time: time.value,
          use_fallback: fallback.checked
        },
        "plan-message"
      );

      if (result) await loadPlans();

    } finally {
      button.disabled = false;
    }
  };

  return form;
}

planForm.onsubmit = async function (event) {
  event.preventDefault();

  const button = planForm.querySelector("button");

  button.disabled = true;

  try {
    const result = await request(
      "POST",
      eventPath + "/plans",
      { label: planForm.elements.label.value.trim() },
      "plan-message"
    );

    if (result) {
      planForm.reset();

      showMessage($("plan-message"), "Plan created.", "ok");

      await loadPlans();
    }
  } finally {
    button.disabled = false;
  }
};

/* Stress test comparisons and saved results. */

function renderComparisonOptions() {
  const container = $("comparison-options");

  container.replaceChildren();

  plans.forEach(plan => {
    const checkbox = document.createElement("input");

    checkbox.type = "checkbox";
    checkbox.name = "plan_ids";
    checkbox.value = plan.id;
    checkbox.disabled = !(plan.items || []).length;

    const label = labelled(plan.label, checkbox);

    label.className = "check-label";

    container.appendChild(label);
  });

  if (!plans.length) {
    container.appendChild(element("p", "Create a plan first."));
  }
}

comparisonForm.onsubmit = async function (event) {
  event.preventDefault();

  const planIds = Array.from(
    comparisonForm.querySelectorAll(
      'input[name="plan_ids"]:checked'
    )
  ).map(input => input.value);

  if (!planIds.length) {
    showMessage(
      $("comparison-message"),
      "Select at least one non-empty plan.",
      "error"
    );

    return;
  }

  if (!snapshot) {
    showMessage(
      $("comparison-message"),
      "Fetch a weather forecast first.",
      "error"
    );

    return;
  }

  const body = {
    plan_ids: planIds,
    runs: Number(comparisonForm.elements.runs.value),
    snapshot_id: snapshot.id
  };

  const seed = comparisonForm.elements.seed.value;

  if (seed !== "") body.seed = Number(seed);

  const button = comparisonForm.querySelector("button");

  button.disabled = true;

  showMessage(
    $("comparison-message"),
    "Running forecast simulations...",
    ""
  );

  try {
    const result = await request(
      "POST",
      eventPath + "/comparisons",
      body,
      "comparison-message"
    );

    if (result) {
      renderComparison(result.data);

      showMessage(
        $("comparison-message"),
        "Comparison completed and saved.",
        "ok"
      );

      await loadComparisons();
    }

  } finally {
    button.disabled = false;
  }
};

function renderComparison(comparison) {
  const container = $("comparison-results");

  container.replaceChildren();

  comparison.results.forEach(result => {
    const card = element("article", undefined, "workspace-card");

    const percentage = result.share_within_tolerance * 100;

    const track = element("div", undefined, "score-track");
    const fill = element("div", undefined, "score-fill");

    fill.style.width =
      Math.max(0, Math.min(100, percentage)) + "%";

    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-label", result.label + " robustness");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "100");
    track.setAttribute("aria-valuenow", percentage.toFixed(1));

    track.appendChild(fill);

    card.append(
      element("h3", result.label),
      element("strong", percentage.toFixed(1) + "% robustness"),
      track,
      element(
        "p",
        "Forecast exposure: " +
        result.exposure_minutes_forecast + " minutes"
      )
    );

    if (result.weakest_activity) {
      card.appendChild(element(
        "p",
        "Weakest activity: " +
        result.weakest_activity.title +
        " (" +
        (result.weakest_activity.share_failing * 100).toFixed(1) +
        "% of simulations failed)"
      ));
    } else {
      card.appendChild(element(
        "p",
        "No activity exceeded its tolerances in the simulations."
      ));
    }

    if (result.activity_breakdown) {
      card.appendChild(element("h3", "Activity breakdown"));

      result.activity_breakdown.forEach(activity => {
        card.appendChild(element(
          "p",
          activity.title + ": " +
          (activity.share_failing * 100).toFixed(1) +
          "% failed"
        ));
      });
    }

    card.append(
      element("p", "Simulations: " + comparison.runs),
      element("p", "Method: " + comparison.method_version),
      element("p", "Seed: " + comparison.seed, "mono"),
      element("p", "Snapshot: " + comparison.snapshot_id, "mono"),
      element("p", "Comparison: " + comparison.id, "mono")
    );

    container.appendChild(card);
  });
}

async function loadComparisons() {
  const result = await request(
    "GET",
    eventPath + "/comparisons",
    undefined,
    "comparison-message"
  );

  if (!result) return;

  const container = $("comparison-history");

  container.replaceChildren();

  if (!result.data.length) {
    container.appendChild(element("p", "No saved comparisons yet."));
  }

  result.data.forEach(comparison => {
    const card = element("article", undefined, "workspace-card");

    card.append(
      element(
        "h3",
        comparison.results.map(result => result.label).join(" vs ")
      ),
      element(
        "p",
        new Date(comparison.created_at).toLocaleString()
      ),
      element("p", comparison.runs + " simulations"),
      action("View results", () => {
        renderComparison(comparison);

        $("comparison-results").scrollIntoView({
          block: "start"
        });
      })
    );

    container.appendChild(card);
  });
}

initialize().catch(error => {
  console.error(error);

  showMessage(
    $("page-message"),
    "Unable to load the event workspace.",
    "error"
  );
});