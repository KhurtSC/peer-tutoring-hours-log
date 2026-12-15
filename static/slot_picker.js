/* Week calendar for picking a time, laid out like Google Calendar. Used by
 * the tutee's request form (data.mode "request"), the tutor's booking
 * form (data.mode "session") and the tutor's free-time form (data.mode
 * "weekly": Monday to Sunday with no dates, because free times repeat
 * every week; it fills in the Day box instead of a date).
 *
 * Instead of typing a date and two times, the user clicks (or drags) on the
 * calendar. The picked time is written into the form's normal date/start/end
 * inputs, so the server sees exactly the same form as before and checks it
 * with the same rules. Without JavaScript the plain inputs stay visible.
 *
 * The calendar shows:
 *   - green shading for free time (any tutor's for the request form's subject;
 *     the tutor's own on the booking form),
 *   - data.events: the tutee's open requests, or the tutor's sessions and the
 *     open requests (click one to book it),
 *   - on the booking form, when the chosen tutee already has a session,
 *   - their own Google Calendar events, if they connected Google (Calendar page),
 *   - Philippine public holidays (from the app's Nager.Date cache).
 */
(function () {
  "use strict";

  const dataEl = document.getElementById("picker-data");
  const form = document.querySelector("form[data-slot-picker]");
  if (!dataEl || !form) return;

  const data = JSON.parse(dataEl.textContent);
  const START_MIN = 7 * 60;   // First row: 7:00
  const END_MIN = 21 * 60;    // Last row ends at 21:00
  const STEP = 30;            // One row = 30 minutes
  const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
  const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const DAY_FULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
                  "August", "September", "October", "November", "December"];

  const inputs = { date: form.elements.date, start: form.elements.start_time, end: form.elements.end_time };
  const subject = form.elements.subject;          // Request form
  const requestSelect = form.elements.request_id; // Booking form
  const tuteeSelect = form.elements.tutee_id;     // Booking form
  const bookingMode = data.mode === "session";
  const weekly = data.mode === "weekly";            // Free-time form
  const daySelect = form.elements.day;

  // The subject decides which free time is shaded and what the new block says.
  function currentSubject() {
    if (subject) return subject.value;
    const chosen = requestSelect && data.requests[requestSelect.value];
    return chosen ? chosen.subject : null;
  }
  function chosenTutee() {
    if (!tuteeSelect) return null;
    if (tuteeSelect.value) return tuteeSelect.value;
    const chosen = requestSelect && data.requests[requestSelect.value];
    return chosen ? String(chosen.tutee_id) : null;
  }
  function eventsOn(key) {
    const dayKey = DAY_KEYS[weekday(fromKey(key))];
    const list = data.events.filter((e) => (e.date ? e.date === key : e.day === dayKey));
    const tutee = chosenTutee();
    if (tutee && data.tutee_busy && data.tutee_busy[tutee]) {
      data.tutee_busy[tutee].filter((b) => b.date === key).forEach((b) => list.push({
        ...b, kind: "tutee", title: "Tutee busy", note: "the tutee has another session",
        clash: `The tutee already has a session at ${b.start}–${b.end}.` }));
    }
    return list;
  }

  // ---------------------------------------------------------------- helpers
  const pad = (n) => String(n).padStart(2, "0");
  const toKey = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  const fromKey = (k) => { const [y, m, d] = k.split("-").map(Number); return new Date(y, m - 1, d); };
  const addDays = (d, n) => { const c = new Date(d); c.setDate(c.getDate() + n); return c; };
  const toMin = (t) => { const [h, m] = t.split(":").map(Number); return h * 60 + m; };
  const hhmm = (m) => `${pad(Math.floor(m / 60))}:${pad(m % 60)}`;
  const weekday = (d) => (d.getDay() + 6) % 7;            // Monday = 0
  const mondayOf = (d) => addDays(d, -weekday(d));
  const overlaps = (a1, a2, b1, b2) => a1 < b2 && b1 < a2;
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  };
  const rowsBetween = (a, b) => (b - a) / STEP;

  // ---------------------------------------------------------------- state
  const today = fromKey(data.today);
  let selection = null;                                     // {date, start, end}
  if (weekly) {
    // Any one week will do: only the weekday of the picked column is used.
    if (daySelect.value && inputs.start.value && inputs.end.value) {
      selection = { date: toKey(addDays(mondayOf(today), DAY_KEYS.indexOf(daySelect.value))),
                    start: toMin(inputs.start.value), end: toMin(inputs.end.value) };
    }
  } else if (inputs.date.value && inputs.start.value && inputs.end.value) {
    selection = { date: inputs.date.value, start: toMin(inputs.start.value), end: toMin(inputs.end.value) };
  }
  const narrow = window.matchMedia("(max-width: 640px)");
  let daysShown = narrow.matches && !weekly ? 3 : 7;
  let first = startFor(selection ? fromKey(selection.date) : today);
  const holidays = {};      // year -> Set of dates, null while loading, false if unavailable
  const busy = {};          // "start|days" -> {events, error}
  let showError = false;

  function startFor(day) {
    return daysShown === 7 ? mondayOf(day) : (day < today ? today : day);
  }
  function visibleDays() {
    return Array.from({ length: daysShown }, (_, i) => addDays(first, i));
  }
  function isPast(day) { return !weekly && day < today; }
  function isHoliday(key) {
    if (weekly) return false;
    const set = holidays[Number(key.slice(0, 4))];
    return set instanceof Set && set.has(key);
  }
  function busyFor(key) {
    const entry = busy[`${toKey(first)}|${daysShown}`];
    return entry ? entry.events.filter((e) => e.date === key) : [];
  }

  // ---------------------------------------------------------------- build
  form.classList.add("picker-on");
  [inputs.date, inputs.start, inputs.end].filter(Boolean).forEach((input) => { input.required = false; });

  const root = el("div", weekly ? "full picker weekly" : "full picker");
  const bar = el("div", "picker-bar");
  const todayBtn = el("button", "secondary small", "Today");
  const prevBtn = el("button", "secondary small icon-only", "‹");
  const nextBtn = el("button", "secondary small icon-only", "›");
  const title = el("strong", "picker-title");
  const google = el("span", "picker-google");
  [todayBtn, prevBtn, nextBtn].forEach((b) => { b.type = "button"; });
  prevBtn.setAttribute("aria-label", "Previous days");
  nextBtn.setAttribute("aria-label", "Next days");
  bar.append(todayBtn, prevBtn, nextBtn, title, google);
  if (weekly) [todayBtn, prevBtn, nextBtn].forEach((b) => { b.style.display = "none"; });

  const legend = el("div", "picker-legend");
  data.legend.forEach(([cls, text]) => {
    const item = el("span", `key ${cls}`);
    item.append(el("i"), document.createTextNode(text));
    legend.append(item);
  });

  const scroll = el("div", "picker-scroll");
  const summary = el("div", "picker-summary");
  summary.setAttribute("aria-live", "polite");
  root.append(bar, legend, scroll, summary);

  const anchor = form.querySelector(".typed");
  form.insertBefore(root, anchor);

  // ---------------------------------------------------------------- render
  function render() {
    const days = visibleDays();
    const subj = currentSubject();
    const last = days[days.length - 1];
    title.textContent = weekly ? "Every week" : first.getMonth() === last.getMonth()
      ? `${MONTHS[first.getMonth()]} ${first.getFullYear()}`
      : `${MONTHS[first.getMonth()].slice(0, 3)} ${first.getFullYear() === last.getFullYear() ? "" : first.getFullYear() + " "}– ${MONTHS[last.getMonth()].slice(0, 3)} ${last.getFullYear()}`;

    const grid = el("div", "picker-grid");
    grid.style.setProperty("--days", daysShown);
    grid.style.setProperty("--rows", rowsBetween(START_MIN, END_MIN));

    // Header row: day names (buttons move the picked time to that day).
    grid.append(el("div", "pk-corner"));
    days.forEach((day) => {
      const key = toKey(day);
      const head = el("button", "pk-head");
      head.type = "button";
      if (weekly) {
        head.append(el("span", "pk-dow", DAY_NAMES[weekday(day)]));
      } else {
        head.append(el("span", "pk-dow", DAY_NAMES[weekday(day)]), el("span", "pk-num", day.getDate()));
        if (key === data.today) head.classList.add("today");
      }
      if (selection && selection.date === key) head.classList.add("picked");
      head.disabled = isHoliday(key);
      head.setAttribute("aria-label", weekly ? DAY_FULL[weekday(day)]
        : `${DAY_NAMES[weekday(day)]} ${day.getDate()} ${MONTHS[day.getMonth()]}`);
      head.addEventListener("click", () => pickDay(key));
      grid.append(head);
    });

    // All-day row: holidays and all-day Google events.
    if (!weekly) grid.append(el("div", "pk-corner pk-allday-label", "all day"));
    if (!weekly) days.forEach((day) => {
      const key = toKey(day);
      const cell = el("div", "pk-allday");
      if (isHoliday(key)) cell.append(el("span", "pk-chip holiday", "Public holiday"));
      busyFor(key).filter((e) => e.all_day).forEach((e) => cell.append(el("span", "pk-chip google", e.title)));
      grid.append(cell);
    });

    // Time gutter.
    const gutter = el("div", "pk-gutter");
    for (let m = START_MIN + 60; m < END_MIN; m += 60) {
      const label = el("span", null, `${((m / 60 + 11) % 12) + 1} ${m < 720 ? "AM" : "PM"}`);
      label.style.top = `calc(${rowsBetween(START_MIN, m)} * var(--slot))`;
      gutter.append(label);
    }
    grid.append(gutter);

    // Day columns.
    days.forEach((day) => {
      const key = toKey(day);
      const col = el("div", "pk-col");
      col.dataset.date = key;
      if (isPast(day)) col.classList.add("past");
      if (isHoliday(key)) col.classList.add("holiday");

      data.free.filter((f) => (!subj || f.subject === subj) && f.day === DAY_KEYS[weekday(day)])
        .forEach((f) => col.append(block("pk-free", toMin(f.start), toMin(f.end))));

      const events = [
        ...eventsOn(key).map((e) => ({
          cls: `pk-event ${e.kind} ${e.status || ""}${requestSelect && e.request_id != null &&
            String(e.request_id) === requestSelect.value ? " chosen" : ""}`,
          start: toMin(e.start), end: toMin(e.end), name: e.title, note: e.note, requestId: e.request_id })),
        ...busyFor(key).filter((e) => !e.all_day).map((e) => ({
          cls: "pk-event google", start: toMin(e.start), end: toMin(e.end), name: e.title, note: "Google" })),
      ].sort((a, b) => a.start - b.start);
      // Side by side when events overlap, like Google Calendar.
      const laneEnds = [];
      events.forEach((ev) => {
        let lane = laneEnds.findIndex((end) => end <= ev.start);
        if (lane === -1) { lane = laneEnds.length; laneEnds.push(0); }
        laneEnds[lane] = ev.end;
        ev.lane = lane;
      });
      events.forEach((ev) => {
        const node = block(ev.cls, ev.start, ev.end);
        if (!node) return;
        node.style.left = `calc(${ev.lane} * (100% - 6px) / ${laneEnds.length})`;
        node.style.width = `calc((100% - 6px) / ${laneEnds.length} - 2px)`;
        node.append(el("strong", null, ev.name), el("span", null, `${hhmm(ev.start)}–${hhmm(ev.end)}`));
        node.title = `${ev.name}, ${hhmm(ev.start)}–${hhmm(ev.end)} (${ev.note})`;
        if (ev.requestId != null && requestSelect) {
          // An open request: clicking it picks that request in the form.
          node.title += ". Click to book it.";
          node.addEventListener("pointerdown", (e) => e.stopPropagation());
          node.addEventListener("click", (e) => { e.stopPropagation(); chooseRequest(String(ev.requestId)); });
        }
        col.append(node);
      });

      if (key === data.today && !weekly) {
        const now = new Date(Date.now() + 8 * 3600 * 1000);  // Philippine time
        const nowMin = now.getUTCHours() * 60 + now.getUTCMinutes();
        if (nowMin > START_MIN && nowMin < END_MIN) {
          const line = el("div", "pk-now");
          line.style.top = `calc(${(nowMin - START_MIN) / STEP} * var(--slot))`;
          col.append(line);
        }
      }

      if (selection && selection.date === key) {
        const node = block("pk-sel", selection.start, selection.end);
        if (node) {
          node.append(el("strong", null, subj || "New session"), el("span", null, `${hhmm(selection.start)}–${hhmm(selection.end)}`));
          col.append(node);
        }
      }

      col.addEventListener("pointerdown", startDrag);
      col.addEventListener("click", tap);
      grid.append(col);
    });

    const keepScroll = scroll.scrollTop;
    scroll.replaceChildren(grid);
    scroll.scrollTop = keepScroll;
    renderGoogle();
    renderSummary();
  }

  function block(cls, start, end) {
    const top = Math.max(start, START_MIN);
    const bottom = Math.min(end, END_MIN);
    if (bottom <= top) return null;
    const node = el("div", cls);
    node.style.top = `calc(${rowsBetween(START_MIN, top)} * var(--slot))`;
    node.style.height = `calc(${rowsBetween(top, bottom)} * var(--slot) - 2px)`;
    return node;
  }

  function renderGoogle() {
    google.replaceChildren();
    const entry = busy[`${toKey(first)}|${daysShown}`];
    if (data.google_connected) {
      google.append(el("span", "g-dot"));
      google.append(document.createTextNode(
        entry && entry.error ? "Google Calendar could not be read" : "Showing your Google Calendar"));
    } else if (data.google_configured) {
      const link = el("a", null, "Connect Google Calendar to see when you're busy");
      link.href = data.calendar_url;
      google.append(link);
    }
  }

  function renderSummary() {
    summary.replaceChildren();
    summary.classList.toggle("error", showError && !selection);
    if (!selection) {
      summary.append(el("span", "pk-hint", showError
        ? "Pick a time on the calendar first: click a slot, or drag to choose a longer time."
        : "Click a slot on the calendar to pick a time, or drag to choose a longer one."));
      return;
    }
    const day = fromKey(selection.date);
    const length = selection.end - selection.start;
    const line = el("div", "pk-picked");
    line.append(el("strong", null, weekly ? `Every ${DAY_FULL[weekday(day)]}`
      : `${DAY_NAMES[weekday(day)]}, ${day.getDate()} ${MONTHS[day.getMonth()]} ${day.getFullYear()}`));
    line.append(document.createTextNode(
      ` · ${hhmm(selection.start)}–${hhmm(selection.end)} (${length % 60 ? (length / 60).toFixed(1) : length / 60} h)`));
    summary.append(line);

    const tools = el("div", "pk-tools");
    [["Earlier", -STEP, -STEP, selection.start - STEP >= START_MIN],
     ["Later", STEP, STEP, selection.end + STEP <= END_MIN],
     ["Shorter", 0, -STEP, length > STEP],
     ["Longer", 0, STEP, selection.end + STEP <= END_MIN]].forEach(([text, ds, de, ok]) => {
      const b = el("button", "secondary small", text);
      b.type = "button";
      b.disabled = !ok;
      b.addEventListener("click", () => setSelection(selection.date, selection.start + ds, selection.end + de));
      tools.append(b);
    });
    summary.append(tools);

    const notes = el("ul", "pk-notes");
    const subj = currentSubject();
    const dk = DAY_KEYS[weekday(day)];
    const free = data.free.some((f) => (!subj || f.subject === subj) && f.day === dk &&
      toMin(f.start) <= selection.start && toMin(f.end) >= selection.end);
    if (isPast(day)) {
      notes.append(el("li", "warn", "This date has already passed."));
    }
    if (isHoliday(selection.date)) {
      notes.append(el("li", "bad", "This is a public holiday, so no session can be booked on it."));
    }
    if (weekly) {
      // Only overlaps with the tutor's other free times are worth a note.
    } else if (bookingMode) {
      notes.append(free
        ? el("li", "good", "This is inside the free time you listed.")
        : el("li", "warn", "This is outside the free time you listed. You can still book it."));
    } else {
      notes.append(free
        ? el("li", "good", `A tutor has listed this time as free for ${subj}.`)
        : el("li", "warn", `No tutor has listed this whole time for ${subj} yet. You can still ask.`));
    }
    // A clash with your own session (or the tutee's) is refused by the server, so it is marked "bad".
    eventsOn(selection.date).filter((e) => e.clash &&
      overlaps(selection.start, selection.end, toMin(e.start), toMin(e.end)))
      .forEach((e) => notes.append(el("li", bookingMode ? "bad" : "warn", e.clash)));
    busyFor(selection.date).filter((e) => e.all_day ||
      overlaps(selection.start, selection.end, toMin(e.start), toMin(e.end)))
      .forEach((e) => notes.append(el("li", "warn", `Busy in your Google Calendar: ${e.title}.`)));
    summary.append(notes);
  }

  // ---------------------------------------------------------------- picking
  function setSelection(date, start, end) {
    start = Math.max(START_MIN, start);
    end = Math.min(END_MIN, Math.max(end, start + STEP));
    selection = { date, start, end };
    if (inputs.date) inputs.date.value = date;
    if (weekly) daySelect.value = DAY_KEYS[weekday(fromKey(date))];
    inputs.start.value = hhmm(start);
    inputs.end.value = hhmm(end);
    showError = false;
    render();
  }

  function chooseRequest(id) {
    const chosen = data.requests[id];
    if (!chosen) return;
    requestSelect.value = id;
    if (tuteeSelect) tuteeSelect.value = String(chosen.tutee_id);
    first = startFor(fromKey(chosen.date));
    setSelection(chosen.date, toMin(chosen.start), toMin(chosen.end));
    loadHolidays();
    loadBusy();
  }

  function pickDay(key) {
    if (selection) setSelection(key, selection.start, selection.end);
    else setSelection(key, 9 * 60, 10 * 60);
  }

  function slotAt(col, clientY) {
    const rect = col.getBoundingClientRect();
    const row = Math.floor(((clientY - rect.top) / rect.height) * rowsBetween(START_MIN, END_MIN));
    return START_MIN + Math.min(Math.max(row, 0), rowsBetween(START_MIN, END_MIN) - 1) * STEP;
  }

  function usable(col) {
    return !col.classList.contains("holiday");  // Past days can be picked, with a warning.
  }

  let drag = null;
  let dragged = false;

  // Mouse and pen: press and drag to choose a range. Touch uses tap (below)
  // so that a finger can still scroll the calendar.
  function startDrag(event) {
    if (event.pointerType === "touch" || event.button !== 0) return;
    const col = event.currentTarget;
    if (!usable(col)) return;
    event.preventDefault();
    const anchorMin = slotAt(col, event.clientY);
    drag = { col, anchorMin, moved: false };
    col.setPointerCapture(event.pointerId);
    col.addEventListener("pointermove", moveDrag);
    col.addEventListener("pointerup", endDrag, { once: true });
    col.addEventListener("pointercancel", endDrag, { once: true });
    showDrag(anchorMin, anchorMin + 2 * STEP);
  }

  function moveDrag(event) {
    if (!drag) return;
    const at = slotAt(drag.col, event.clientY);
    if (at !== drag.anchorMin) drag.moved = true;
    if (drag.moved) showDrag(Math.min(drag.anchorMin, at), Math.max(drag.anchorMin, at) + STEP);
  }

  function showDrag(start, end) {
    drag.start = start;
    drag.end = Math.min(end, END_MIN);
    let ghost = drag.col.querySelector(".pk-sel.dragging");
    if (!ghost) {
      ghost = el("div", "pk-sel dragging");
      drag.col.append(ghost);
    }
    ghost.style.top = `calc(${rowsBetween(START_MIN, drag.start)} * var(--slot))`;
    ghost.style.height = `calc(${rowsBetween(drag.start, drag.end)} * var(--slot) - 2px)`;
    ghost.textContent = `${hhmm(drag.start)}–${hhmm(drag.end)}`;
  }

  function endDrag() {
    const { col, start, end } = drag;
    col.removeEventListener("pointermove", moveDrag);
    drag = null;
    dragged = true;
    setSelection(col.dataset.date, start, end);
  }

  function tap(event) {
    if (dragged) { dragged = false; return; }   // Already handled by the drag.
    const col = event.currentTarget;
    if (!usable(col)) return;
    const at = slotAt(col, event.clientY);
    setSelection(col.dataset.date, at, at + 2 * STEP);
  }

  // ---------------------------------------------------------------- loading
  function loadHolidays() {
    if (weekly) return;
    const years = new Set(visibleDays().map((d) => d.getFullYear()));
    years.forEach((year) => {
      if (year in holidays) return;
      holidays[year] = null;
      fetch(`${data.holidays_url}${year}.json`, { credentials: "same-origin" })
        .then((r) => (r.ok ? r.json() : Promise.reject()))
        .then((body) => { holidays[year] = body.available ? new Set(body.dates) : false; })
        .catch(() => { holidays[year] = false; })
        .finally(render);
    });
  }

  function loadBusy() {
    if (weekly || !data.google_connected) return;
    const key = `${toKey(first)}|${daysShown}`;
    if (key in busy) return;
    busy[key] = { events: [], error: null };
    fetch(`${data.busy_url}?start=${toKey(first)}&days=${daysShown}`, { credentials: "same-origin" })
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((body) => { busy[key] = { events: body.events || [], error: body.error || null }; })
      .catch(() => { busy[key] = { events: [], error: "unreachable" }; })
      .finally(render);
  }

  function go(newFirst) {
    first = newFirst;
    render();
    loadHolidays();
    loadBusy();
  }

  todayBtn.addEventListener("click", () => go(startFor(today)));
  prevBtn.addEventListener("click", () => go(addDays(first, -daysShown)));
  nextBtn.addEventListener("click", () => go(addDays(first, daysShown)));
  if (subject) subject.addEventListener("change", render);
  if (tuteeSelect) tuteeSelect.addEventListener("change", render);
  if (requestSelect) {
    requestSelect.addEventListener("change", () => {
      if (requestSelect.value) chooseRequest(requestSelect.value);
      else render();
    });
  }
  if (weekly) {
    daySelect.addEventListener("change", () => {
      const key = toKey(addDays(first, DAY_KEYS.indexOf(daySelect.value)));
      if (selection) setSelection(key, selection.start, selection.end);
    });
  }
  narrow.addEventListener("change", () => {
    if (weekly) return;
    daysShown = narrow.matches ? 3 : 7;
    go(startFor(selection ? fromKey(selection.date) : first));
  });

  form.addEventListener("submit", (event) => {
    if (!selection) {
      event.preventDefault();
      showError = true;
      renderSummary();
      root.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  });

  if (!selection && requestSelect && data.requests[requestSelect.value]) {
    chooseRequest(requestSelect.value);   // Came from "Book" on the requests page.
  } else {
    go(first);
  }
  // Start the view around the late morning, like Google Calendar does.
  scroll.scrollTop = (selection ? rowsBetween(START_MIN, Math.max(START_MIN, selection.start - 60)) : 2) *
    parseFloat(getComputedStyle(scroll.firstChild).getPropertyValue("--slot-px") || 24);
})();
