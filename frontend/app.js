const state = {
  account: null,
  sessionId: null,
  checkingSessionId: null,
  view: "overview",
  registering: false,
  renderId: 0,
  billPeriod: null, // An empty string selects all bills.
  studentSearch: null,
  paymentSearch: null,
};

const studentPages = {
  overview: "Overview", transfers: "Room changes", maintenance: "Maintenance",
  bills: "Utility bills", profile: "My profile",
};
const administratorPages = {
  overview: "Overview", transfers: "Room changes", maintenance: "Maintenance",
  rooms: "Room status", students: "Student information", payments: "Payment status", profile: "My profile",
};
const statusNames = {
  pending: "Pending", approved: "Approved", rejected: "Rejected",
  in_progress: "In progress", completed: "Completed", paid: "Paid", unpaid: "Unpaid",
};
const currency = new Intl.NumberFormat("en", { style: "currency", currency: "CNY" });
const noticeTimers = new WeakMap();
const SUCCESS_NOTICE_MS = 8000;

// Find a fixed element in the page shell.
function element(id) {
  return document.getElementById(id);
}

// Escape text before inserting it into HTML or a quoted attribute.
function escapeHtml(value) {
  return String(value ?? "").replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}

// Send a same-origin request bound to the session displayed by this tab.
async function api(path, data) {
  const sessionId = state.sessionId;
  const headers = {};
  if (sessionId) headers["X-Dormitory-Session"] = sessionId;
  if (data !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method: data === undefined ? "GET" : "POST",
      headers,
      body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    throw new Error("Could not reach the housing server. Check that it is running and retry.");
  }
  const result = await response.json();
  if (!response.ok) {
    if (sessionId && sessionId === state.sessionId &&
        (response.status === 401 || result.code === "SESSION_CHANGED")) {
      showAuth();
      setNotice("auth-notice", result.error, true);
    }
    throw new Error(result.error || "The request failed.");
  }
  return result;
}

// Clear feedback and cancel any timer attached to it.
function hideNotice(notice) {
  clearTimeout(noticeTimers.get(notice));
  noticeTimers.delete(notice);
  notice.hidden = true;
  notice.querySelector(".notice-text").textContent = "";
}

// Show feedback and schedule dismissal for successful outcomes.
function setNotice(id, message = "", error = false) {
  const notice = element(id);
  hideNotice(notice);
  if (!message) return;
  notice.classList.toggle("error", error);
  notice.hidden = false;
  notice.querySelector(".notice-text").textContent = message;
  if (!error) noticeTimers.set(notice, setTimeout(hideNotice, SUCCESS_NOTICE_MS, notice));
}

// Dismiss the feedback selected by the user.
function dismissNotice(event) {
  const button = event.target.closest("[data-dismiss-notice]");
  if (button) hideNotice(button.closest(".notice"));
}

// Open the sign-in screen and discard private data from the previous session.
function showAuth() {
  state.account = null;
  state.sessionId = null;
  state.renderId += 1;
  if (element("report-dialog").open) element("report-dialog").close();
  element("portal").hidden = true;
  element("content").replaceChildren();
  element("report-content").replaceChildren();
  element("navigation").replaceChildren();
  element("account-name").textContent = "";
  element("account-role").textContent = "";
  element("avatar").textContent = "";
  setNotice("notice");
  setNotice("report-notice");
  element("auth").hidden = false;
  element("auth-form").reset();
  element("auth-username").disabled = false;
  element("auth-password").disabled = false;
  element("auth-submit").disabled = false;
  element("auth-switch").disabled = false;
  setAuthMode(false);
}

// Switch the authentication form between sign-in and student registration.
function setAuthMode(registering) {
  state.registering = registering;
  element("auth-title").textContent = registering ? "Create a student account" : "Sign in";
  element("auth-submit").textContent = registering ? "Create account" : "Sign in";
  element("auth-switch").textContent = registering ? "Back to sign in" : "Create a student account";
  element("name-field").hidden = !registering;
  element("full-name").disabled = !registering;
  element("full-name").required = registering;
  const password = element("auth-password");
  password.autocomplete = registering ? "new-password" : "current-password";
  password.minLength = registering ? 8 : 0;
  password.value = "";
  setNotice("auth-notice");
}

// Toggle the authentication view and focus its first editable field.
function switchAuthMode() {
  setAuthMode(!state.registering);
  element(state.registering ? "full-name" : "auth-username").focus();
}

// Submit sign-in or student registration using the visible form.
async function submitAuth(event) {
  event.preventDefault();
  const values = Object.fromEntries(new FormData(event.currentTarget));
  const button = element("auth-submit");
  button.disabled = true;
  element("auth-switch").disabled = true;
  setNotice("auth-notice");
  try {
    if (state.registering) {
      await api("register", values);
      setAuthMode(false);
      element("auth-username").value = values.username;
      element("auth-password").focus();
      setNotice("auth-notice", "Account created. Sign in to continue.");
    } else {
      await openPortal(await api("login", values));
    }
  } catch (error) {
    setNotice("auth-notice", error.message, true);
  } finally {
    button.disabled = false;
    element("auth-switch").disabled = false;
  }
}

// Populate the portal shell and open the current role's overview.
async function openPortal({ account, session_id }) {
  state.account = account;
  state.sessionId = session_id;
  state.billPeriod = null;
  state.studentSearch = null;
  state.paymentSearch = null;
  const pages = account.role === "student" ? studentPages : administratorPages;
  let links = "";
  for (const [view, label] of Object.entries(pages)) {
    links += `<button class="side-button" type="button" data-view="${view}">${label}</button>`;
  }
  element("navigation").innerHTML = links;
  element("account-name").textContent = account.full_name;
  element("account-role").textContent = account.role === "student" ? "Student" : "Administrator";
  element("avatar").textContent = account.full_name.trim().slice(0, 1).toUpperCase();
  element("auth").hidden = true;
  element("portal").hidden = false;
  await navigate("overview");
}

// Switch pages and mark the active navigation button.
async function navigate(view) {
  if (view === "bills" && state.view !== view) state.billPeriod = null;
  state.view = view;
  setNotice("notice");
  const pages = state.account.role === "student" ? studentPages : administratorPages;
  const heading = element("page-title");
  heading.textContent = pages[view];
  heading.focus({ preventScroll: true });
  for (const button of element("navigation").querySelectorAll("[data-view]")) {
    if (button.dataset.view === view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  await loadView();
}

// Load the current page and discard responses from earlier navigation.
async function loadView() {
  const renderId = ++state.renderId;
  const content = element("content");
  content.setAttribute("aria-busy", "true");
  content.innerHTML = '<p class="muted">Loading…</p>';
  try {
    const html = await renderView(state.view, state.account.role);
    if (renderId === state.renderId) content.innerHTML = html;
  } catch (error) {
    if (renderId === state.renderId) {
      content.replaceChildren();
      setNotice("notice", error.message, true);
    }
  } finally {
    if (renderId === state.renderId) content.setAttribute("aria-busy", "false");
  }
}

// Render a panel with a heading and its associated content.
function panel(title, body) {
  return `<section class="card panel"><h2>${escapeHtml(title)}</h2>${body}</section>`;
}

// Render a text-labeled status with a state-specific color.
function badge(status) {
  return `<span class="status ${escapeHtml(status)}">${escapeHtml(statusNames[status] || status)}</span>`;
}

// Render a scrollable data table or an explicit empty result.
function table(headings, rows, empty) {
  if (!rows) return `<p class="empty">${escapeHtml(empty)}</p>`;
  let columns = "";
  for (const heading of headings) columns += `<th scope="col">${escapeHtml(heading)}</th>`;
  return `<div class="table-scroll" tabindex="0"><table><thead><tr>${columns}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

// Show the student's assignment, roommates, and the occupancy of other rooms.
async function studentOverview() {
  const [{ assignment, roommates }, { rooms }] = await Promise.all([
    api("assignment"), api("rooms"),
  ]);
  const availability = panel("Room availability", roomTable(rooms, assignment?.id));
  if (!assignment) {
    return panel("Current assignment", '<p class="empty">You do not have a room assignment yet.</p>')
      + availability;
  }
  let names = "";
  for (const name of roommates) names += `<li>${escapeHtml(name)}</li>`;
  return `<div class="split">
    <section class="room-hero" aria-label="Current assignment">
      <div><p>Current assignment</p><h2>Room ${escapeHtml(assignment.number)}</h2><p>Building ${escapeHtml(assignment.building)}</p></div>
      <p class="room-capacity">${assignment.occupancy} of ${assignment.capacity} beds occupied</p>
    </section>
    ${panel("Roommates", names ? `<ul class="roommates">${names}</ul>` : '<p class="empty">No roommates assigned.</p>')}
  </div>${availability}
  <div class="row-actions">
    <button data-view="transfers">Request a room change</button>
    <button class="secondary" data-view="maintenance">Report an issue</button>
  </div>`;
}

// Render room-change rows with decisions where the administrator can act.
function transferTable(requests, administrator, showRetry = false) {
  let rows = "";
  for (const request of requests) {
    let actions = "";
    if (administrator && request.status === "pending") {
      actions = `<button data-decision="approve" data-id="${request.id}">Approve</button>
        <button class="secondary" data-decision="reject" data-id="${request.id}">Reject</button>`;
    } else if (administrator && showRetry && request.status === "approved") {
      actions = `<button class="secondary" data-decision="approve" data-id="${request.id}">Approve</button>`;
    }
    rows += `<tr><td>A${request.id}</td>${administrator ? `<td>${escapeHtml(request.student_name)}</td>` : ""}
      <td>${escapeHtml(request.source_building)} · ${escapeHtml(request.source_room)}</td>
      <td>${escapeHtml(request.target_building)} · ${escapeHtml(request.target_room)}</td>
      ${administrator ? `<td>${request.target_vacancies}</td>` : ""}
      <td>${badge(request.status)}</td>${administrator ? `<td><div class="row-actions">${actions}</div></td>` : ""}</tr>`;
  }
  const headings = administrator
    ? ["Request", "Student", "From", "To", "Free beds", "Status", "Actions"]
    : ["Request", "From", "To", "Status"];
  return table(headings, rows, "No room-change requests.");
}

// Render maintenance records and the next action for each administrator row.
function maintenanceTable(requests, administrator) {
  let rows = "";
  for (const request of requests) {
    let next = "";
    if (administrator && request.status === "pending") {
      next = `<button data-status="in_progress" data-id="${request.id}">Start work</button>`;
    } else if (administrator && request.status === "in_progress") {
      next = `<button data-status="completed" data-id="${request.id}">Complete</button>`;
    }
    rows += `<tr><td>R${request.id}</td>${administrator ? `<td>${escapeHtml(request.student_name)}</td>` : ""}
      <td>${escapeHtml(request.building)} · ${escapeHtml(request.room)}</td>
      <td class="issue">${escapeHtml(request.issue)}</td><td>${badge(request.status)}</td>
      <td><div class="row-actions"><button class="secondary" data-report="${request.id}">View R${request.id}</button>${next}</div></td></tr>`;
  }
  const headings = administrator ? ["Request", "Student", "Room", "Issue", "Status", "Actions"]
    : ["Request", "Room", "Issue", "Status", "Actions"];
  return table(headings, rows, "No maintenance requests.");
}

// Show the administrator's pending room changes and open maintenance work.
async function administratorOverview() {
  const [{ requests: changes }, { requests: reports }] = await Promise.all([
    api("room-changes"), api("maintenance-requests"),
  ]);
  const open = [];
  for (const report of reports) if (report.status !== "completed") open.push(report);
  return `<div class="metrics">
    ${panel("Pending room changes", `<p class="metric-number">${changes.length}</p>`)}
    ${panel("Open maintenance requests", `<p class="metric-number">${open.length}</p>`)}
  </div>
  ${panel("Room-change queue", transferTable(changes, true))}
  ${panel("Maintenance queue", maintenanceTable(open, true))}`;
}

// Show the room-change form and history or the administrator's decision queues.
async function transfersView(administrator) {
  if (administrator) {
    const { requests } = await api("room-changes?status=all");
    const pending = [];
    const decided = [];
    for (const request of requests) (request.status === "pending" ? pending : decided).push(request);
    return panel("Pending requests", transferTable(pending, true))
      + panel("Decision history", transferTable(decided, true, true));
  }
  const [{ rooms }, { requests }] = await Promise.all([api("rooms"), api("room-changes")]);
  let options = "";
  for (const room of rooms) {
    options += `<option value="${room.id}">${escapeHtml(room.building)} · Room ${escapeHtml(room.number)} (${room.vacancies} free)</option>`;
  }
  return panel("Request a room change", `<form class="form-row" data-action="transfer">
    <label>Target room<select name="target_room_id" required><option value="">Choose a room</option>${options}</select></label>
    <button type="submit">Submit request</button></form>`)
    + panel("My requests", transferTable(requests, false));
}

// Show maintenance history and let an assigned student report an issue.
async function maintenanceView(administrator) {
  const { requests } = await api("maintenance-requests");
  if (administrator) return panel("Maintenance requests", maintenanceTable(requests, true));
  const { assignment } = await api("assignment");
  const form = assignment ? `<form class="form-stack field-limit" data-action="report" data-room="${assignment.id}">
    <label>Room<input readonly value="${escapeHtml(assignment.building)} · ${escapeHtml(assignment.number)}"></label>
    <label>Issue<textarea name="issue" maxlength="1000" required></textarea></label>
    <button type="submit">Submit report</button></form>`
    : '<p class="empty">A current room assignment is required to submit a report.</p>';
  return panel("Report an issue", form) + panel("My maintenance requests", maintenanceTable(requests, false));
}

// Render room counts and optionally mark the student's current room.
function roomTable(rooms, currentRoomId = null) {
  let rows = "";
  for (const room of rooms) {
    const current = room.id === currentRoomId;
    rows += `<tr${current ? ' class="current-room-row"' : ""}><td>${escapeHtml(room.building)}</td>
      <td>${escapeHtml(room.number)}${current ? ' <span class="status current-room">Your room</span>' : ""}</td><td>${room.capacity}</td>
      <td>${room.occupancy} / ${room.capacity}</td><td>${room.vacancies}</td></tr>`;
  }
  return table(["Building", "Room", "Capacity", "Occupied", "Free beds"], rows, "No rooms found.");
}

// Load the administrator's room occupancy view.
async function roomsView() {
  const { rooms } = await api("rooms");
  return panel("Room occupancy", roomTable(rooms));
}

// Build a query string from filled billing filters.
function billingQuery({ full_name, username, period, bill_id }) {
  const query = new URLSearchParams();
  if (full_name) query.set("full_name", full_name);
  if (username) query.set("username", username);
  if (period) query.set("period", period);
  if (bill_id) query.set("bill_id", bill_id.replace(/^[Bb]/, "").replace(/^0+(?=[0-9])/, ""));
  return query.size ? `?${query}` : "";
}

// Format original billing room, exact utility amounts, and payment status.
function billsTable(bills, showStudent = false) {
  let rows = "";
  for (const bill of bills) {
    const student = showStudent ? `<td>${escapeHtml(bill.student_name)} (${escapeHtml(bill.student_username)})</td>` : "";
    rows += `<tr><td>B${String(bill.id).padStart(2, "0")}</td>${student}<td>${escapeHtml(bill.billing_period)}</td>
      <td>${escapeHtml(bill.building)} · ${escapeHtml(bill.room)}</td>
      <td class="amount">${currency.format(bill.water_fee_cents / 100)}</td>
      <td class="amount">${currency.format(bill.electricity_fee_cents / 100)}</td>
      <td class="amount">${currency.format(bill.total_fee_cents / 100)}</td><td>${badge(bill.status)}</td></tr>`;
  }
  const headings = ["Bill", "Period", "Billed room", "Water", "Electricity", "Total", "Payment"];
  if (showStudent) headings.splice(1, 0, "Student");
  return table(headings, rows, "No bills match the selected filters.");
}

// Show bills only after the student chooses a month or requests all bills.
async function billsView() {
  const period = state.billPeriod;
  const filters = panel("Billing period", `<form class="form-row" data-action="bills">
      <label>Month<input name="period" type="month" required value="${escapeHtml(period)}"></label>
      <button type="submit">Find bills</button>
      <button class="secondary" type="submit" value="all" formnovalidate>Show all bills</button></form>`);
  if (period === null) {
    return filters + panel("My utility bills", '<p class="empty">Choose a month or select Show all bills.</p>');
  }
  const { bills } = await api(`bills${billingQuery({ period })}`);
  const heading = period ? "My utility bills" : "All my utility bills";
  return filters + panel(heading, billsTable(bills));
}

// Render the phone editor for a specific account.
function phoneForm(profile, action) {
  return `<form class="form-row field-limit" data-action="${action}" data-username="${escapeHtml(profile.username)}">
      <label>Phone<input name="phone" type="tel" autocomplete="tel" maxlength="32" required value="${escapeHtml(profile.phone)}"></label>
      <button type="submit">Save phone</button></form>`;
}

// Render contact details and the editor for the signed-in account.
function profileForm(profile) {
  return `<dl class="details"><dt>Name</dt><dd>${escapeHtml(profile.full_name)}</dd><dt>Username</dt><dd>${escapeHtml(profile.username)}</dd></dl>
    ${phoneForm(profile, "own-phone")}`;
}

// Report a failed lookup while keeping the search form visible.
function lookupError(error) {
  return `<div class="notice error">
    <p class="notice-text" role="status">${escapeHtml(error.message)}</p>
    <button class="notice-dismiss" type="button" data-dismiss-notice aria-label="Dismiss message">×</button>
  </div>`;
}

// Search students and give each matching account its own phone editor.
async function studentInformationView() {
  const search = state.studentSearch;
  const lookup = panel("Find students", `<form class="form-row" data-action="student-search">
    <label>Name, username, or phone<input name="search" maxlength="100" value="${escapeHtml(search)}"></label>
    <button type="submit">Find students</button>
    <button class="secondary" type="submit" value="all">Show all students</button></form>`);
  if (search === null) return lookup;
  try {
    const { students } = await api(search ? `students?search=${encodeURIComponent(search)}` : "students");
    let rows = "";
    for (const student of students) {
      rows += `<tr><td>${escapeHtml(student.full_name)}</td><td>${escapeHtml(student.username)}</td>
        <td>${escapeHtml(student.phone || "—")}</td>
        <td><details class="student-phone-editor"><summary>Edit phone</summary>
          ${phoneForm(student, "student-phone")}</details></td></tr>`;
    }
    return lookup + panel("Students", table(["Name", "Username", "Phone", "Actions"], rows, "No students match your search."));
  } catch (error) {
    return lookup + lookupError(error);
  }
}

// Search payment records using the administrator's selected filters.
async function paymentStatusView() {
  const filters = state.paymentSearch;
  const { full_name, username, period, bill_id } = filters || {};
  const lookup = panel("Find bills", `<form class="form-row" data-action="payment-search">
    <label>Student name<input name="full_name" maxlength="100" value="${escapeHtml(full_name)}"></label>
    <label>Student username<input name="username" maxlength="40" value="${escapeHtml(username)}"></label>
    <label>Billing month<input name="period" type="month" value="${escapeHtml(period)}"></label>
    <label>Bill number<input name="bill_id" pattern="[Bb]?[0-9]+" value="${escapeHtml(bill_id)}"></label>
    <button type="submit">Find bills</button>
    <button class="secondary" type="submit" value="all" formnovalidate>Show all bills</button></form>`);
  if (filters === null) return lookup;
  try {
    const { bills } = await api(`payment-status${billingQuery(filters)}`);
    return lookup + panel("Student bills", billsTable(bills, true));
  } catch (error) {
    return lookup + lookupError(error);
  }
}

// Select the renderer for the current workspace page.
async function renderView(view, role) {
  const administrator = role === "administrator";
  if (view === "overview") return administrator ? administratorOverview() : studentOverview();
  if (view === "transfers") return transfersView(administrator);
  if (view === "maintenance") return maintenanceView(administrator);
  if (view === "rooms") return roomsView();
  if (view === "bills") return billsView();
  if (view === "students") return studentInformationView();
  if (view === "payments") return paymentStatusView();
  const { profile } = await api("profile");
  return panel("Contact details", profileForm(profile));
}

// Submit a form in the workspace and keep its values on failure.
async function submitWorkspace(event) {
  const form = event.target.closest("form[data-action]");
  if (!form) return;
  event.preventDefault();
  const values = Object.fromEntries(new FormData(form));
  const button = event.submitter || form.querySelector("button");
  const renderId = state.renderId;
  const action = form.dataset.action;
  let message = "";
  button.disabled = true;
  setNotice("notice");
  try {
    if (action === "transfer") {
      const { request } = await api("room-changes", { target_room_id: Number(values.target_room_id) });
      message = `Request A${request.id} submitted. Status: Pending.`;
    } else if (action === "report") {
      const { request, duplicate } = await api("maintenance-requests", {
        room_id: Number(form.dataset.room), issue: values.issue,
      });
      message = duplicate ? `This issue is already open as R${request.id}.` : `Report R${request.id} submitted.`;
    } else if (action === "own-phone" || action === "student-phone") {
      const path = action === "own-phone" ? "profile" : `students/${encodeURIComponent(form.dataset.username)}/profile`;
      await api(path, { phone: values.phone });
      message = "Phone number saved.";
    } else if (action === "bills") {
      state.billPeriod = button.value === "all" ? "" : values.period || null;
    } else if (action === "student-search") {
      const search = values.search.trim();
      if (!search && button.value !== "all") throw new Error("Enter a name, username, or phone number.");
      state.studentSearch = button.value === "all" ? "" : search;
    } else if (action === "payment-search") {
      const filters = {
        full_name: values.full_name.trim(), username: values.username.trim(),
        period: values.period, bill_id: values.bill_id,
      };
      if (button.value !== "all" && !Object.values(filters).some(Boolean)) {
        throw new Error("Enter at least one bill filter.");
      }
      state.paymentSearch = button.value === "all" ? {} : filters;
    }
    if (renderId === state.renderId) {
      setNotice("notice", message);
      await loadView();
    }
  } catch (error) {
    if (renderId === state.renderId) setNotice("notice", error.message, true);
  } finally {
    button.disabled = false;
  }
}

// Read and display a maintenance report, with an edit form for its student owner.
async function openReport(id) {
  const dialog = element("report-dialog");
  const renderId = state.renderId;
  const { request } = await api(`maintenance-requests/${id}`);
  if (renderId !== state.renderId) return;
  const canEdit = state.account.role === "student" && request.status === "pending";
  element("report-title").textContent = `Maintenance request R${request.id}`;
  element("report-content").innerHTML = `<dl class="details">
    <dt>Room</dt><dd>${escapeHtml(request.building)} · ${escapeHtml(request.room)}</dd>
    <dt>Status</dt><dd>${badge(request.status)}</dd><dt>Issue</dt><dd>${escapeHtml(request.issue)}</dd></dl>
    ${canEdit ? `<form class="form-stack" data-report-id="${request.id}">
      <label>Edit description<textarea name="issue" maxlength="1000" required>${escapeHtml(request.issue)}</textarea></label>
      <button type="submit">Save description</button></form>` : ""}`;
  setNotice("report-notice");
  if (!dialog.open) dialog.showModal();
}

// Save an edited maintenance description and refresh the open report.
async function submitReportEdit(event) {
  const form = event.target.closest("[data-report-id]");
  if (!form) return;
  event.preventDefault();
  const button = event.submitter || form.querySelector("button");
  button.disabled = true;
  try {
    const { request } = await api(`maintenance-requests/${form.dataset.reportId}/issue`, {
      issue: new FormData(form).get("issue"),
    });
    await loadView();
    if (state.account && element("report-dialog").open) {
      await openReport(request.id);
      setNotice("report-notice", `R${request.id} description saved.`);
    }
  } catch (error) {
    setNotice("report-notice", error.message, true);
  } finally {
    button.disabled = false;
  }
}

// Handle navigation and actions from the dynamically rendered tables.
async function clickPortal(event) {
  const button = event.target.closest("button[data-view], button[data-decision], button[data-status], button[data-report]");
  if (!button) return;
  if (button.dataset.view) {
    await navigate(button.dataset.view);
    return;
  }
  const renderId = state.renderId;
  button.disabled = true;
  try {
    const { decision, id, status, report } = button.dataset;
    if (report) {
      await openReport(report);
      return;
    }
    let message;
    if (decision) {
      const result = await api(`room-changes/${id}/decision`, { decision });
      const label = statusNames[result.request.status].toLowerCase();
      message = result.already_processed ? `Request A${id} was already ${label}.` : `Request A${id} ${label}.`;
    } else {
      const { request } = await api(`maintenance-requests/${id}/status`, { status });
      message = `R${id} · ${statusNames[request.status]}.`;
    }
    if (renderId === state.renderId) {
      setNotice("notice", message);
      await loadView();
    }
  } catch (error) {
    if (renderId === state.renderId) setNotice("notice", error.message, true);
  } finally {
    button.disabled = false;
  }
}

// Refresh the visible page from the server.
async function refreshView() {
  setNotice("notice");
  await loadView();
}

// End the current session and return to the sign-in screen.
async function signOut() {
  try {
    await api("logout", {});
    showAuth();
  } catch (error) {
    setNotice("notice", error.message, true);
  }
}

// Check the session when the user returns to a visible tab.
async function checkActiveSession() {
  const sessionId = state.sessionId;
  if (document.hidden || !sessionId || state.checkingSessionId === sessionId) return;

  state.checkingSessionId = sessionId;
  try {
    await api("session");
  } catch (error) {
    if (state.sessionId === sessionId) setNotice("notice", error.message, true);
  } finally {
    if (state.checkingSessionId === sessionId) state.checkingSessionId = null;
  }
}

// Restore a live session on reload or enable sign-in for a new session.
async function start() {
  try {
    await openPortal(await api("session"));
  } catch (error) {
    showAuth();
    if (error.message !== "Sign in to continue.") setNotice("auth-notice", error.message, true);
  }
}

element("auth-form").addEventListener("submit", submitAuth);
element("auth-switch").addEventListener("click", switchAuthMode);
element("portal").addEventListener("click", clickPortal);
element("content").addEventListener("submit", submitWorkspace);
element("report-dialog").addEventListener("submit", submitReportEdit);
element("refresh").addEventListener("click", refreshView);
element("sign-out").addEventListener("click", signOut);
document.addEventListener("click", dismissNotice);
window.addEventListener("focus", checkActiveSession);
document.addEventListener("visibilitychange", checkActiveSession);
start();
