/* Stockholm Guide: thin editorial adapter for FullCalendar Standard (MIT).
 * The calendar engine provides month/date/list navigation; our only custom work
 * is the verified editorial tags, filters, source links and flexible-date list.
 */
(() => {
  "use strict";
  const source = document.getElementById("calendar-data");
  if (!source) return;
  const guide = JSON.parse(source.textContent);
  const events = guide.events;
  const futureClosings = guide.future_closings || [];
  const $ = id => document.getElementById(id);
  const today = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Europe/Stockholm", year: "numeric", month: "2-digit", day: "2-digit"
  }).format(new Date());
  let selected = events.map(e => e.date).filter(date => date && date >= today).sort()[0]
    || events.map(e => e.date).filter(Boolean).sort()[0]
    || guide.window_start;
  let category = "all";
  let search = "";
  let scope = today > guide.window_end ? "all" : "upcoming";
  let mode = new URLSearchParams(location.search).get("view") === "calendar" ? "calendar" : "list";
  if (mode === "calendar") scope = "day";

  const text = (tag, className, value) => {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (value != null) el.textContent = String(value);
    return el;
  };
  const formatDate = date => new Intl.DateTimeFormat("en-GB", {
    timeZone: "UTC", weekday: "long", day: "numeric", month: "long", year: "numeric"
  }).format(new Date(date + "T12:00:00Z"));
  const filtered = () => events.filter(e =>
    (category === "all" || (category === "last_chance" ? e.last_chance : category === "ongoing" ? e.kind !== "event" : e.section === category))
    && [e.title, e.venue, e.description, e.dates].join(" ").toLocaleLowerCase().includes(search)
  );

  // Browser-only personal calendar downloads. Never alters the read-only
  // subscription feed or publishes a multi-day busy calendar block.
  const icalEscape = value => String(value || "")
    .replace(/\\/g, "\\\\").replace(/\r\n?/g, "\n")
    .replace(/\n/g, "\\n").replace(/;/g, "\\;").replace(/,/g, "\\,");
  const encoder = new TextEncoder();
  function foldICal(line) {
    const output = [];
    let chunk = "", length = 0;
    for (const letter of line) {
      const bytes = encoder.encode(letter).length;
      if (length + bytes > 75) {
        output.push(chunk);
        chunk = " " + letter;
        length = 1 + bytes;
      } else {
        chunk += letter;
        length += bytes;
      }
    }
    output.push(chunk);
    return output.join("\r\n");
  }
  const asICalDay = date => date.replace(/-/g, "");
  const nextICalDay = date => {
    const [y, m, d] = date.split("-").map(Number);
    return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10).replace(/-/g, "");
  };
  function personalICal(e, choice) {
    const chosenDay = choice.date || "";
    const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
    const notes = [
      e.description || "",
      e.dates || "",
      choice.allDay
        ? "Personal visit reminder only. Check opening hours and booking with the organizer."
        : choice.endUtc ? "Check booking with the organizer." : "End time not confirmed; check organizer.",
      "Official event page: " + e.url
    ].filter(Boolean).join("\n");
    const lines = [
      "BEGIN:VCALENDAR", "VERSION:2.0",
      "PRODID:-//The Stockholm Guide//Personal event import//EN",
      "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
      "BEGIN:VEVENT",
      "UID:" + asICalDay(chosenDay) + (choice.startUtc ? "-" + choice.startUtc : "") + "-" + e.id.replace(/[^a-zA-Z0-9-]/g, "") + "@fixingman.github.io",
      "DTSTAMP:" + stamp,
      "SUMMARY:" + icalEscape(e.title),
      "DESCRIPTION:" + icalEscape(notes),
      "LOCATION:" + icalEscape(e.venue)
    ];
    if (choice.allDay) {
      lines.push("DTSTART;VALUE=DATE:" + asICalDay(chosenDay));
      lines.push("DTEND;VALUE=DATE:" + nextICalDay(chosenDay));
      lines.push("TRANSP:TRANSPARENT", "STATUS:TENTATIVE");
    } else {
      lines.push("DTSTART:" + choice.startUtc);
      if (choice.endUtc) lines.push("DTEND:" + choice.endUtc);
    }
    lines.push("URL:" + e.url, "END:VEVENT", "END:VCALENDAR");
    return lines.map(foldICal).join("\r\n") + "\r\n";
  }
  function downloadPersonalICal(e, choice) {
    const blob = new Blob([personalICal(e, choice)], {type: "text/calendar;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "stockholm-guide-" + asICalDay(choice.date) + ".ics";
    document.body.append(link);
    link.click();
    link.remove();
    // Give browsers (especially mobile) enough time to initiate the download.
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  function visitPicker(e, selectedDate) {
    const details = text("details", "visit-picker");
    const summary = text("summary", "", "Choose a visit date");
    const label = text("label", "", "Your visit day");
    const input = document.createElement("input");
    input.type = "date";
    input.className = "visit-date";
    input.min = e.visit_window.start;
    input.max = e.visit_window.end;
    if (selectedDate && selectedDate >= input.min && selectedDate <= input.max) input.value = selectedDate;
    input.required = true;
    label.append(input);
    const button = text("button", "personal-download", "Add chosen day (.ics)");
    button.type = "button";
    const note = text("p", "visit-picker-note", "A free, all-day personal reminder, not an appointment. Your chosen day is not a guarantee of opening hours or availability; check the organizer first.");
    const message = text("p", "visit-picker-status");
    message.setAttribute("role", "status");
    button.addEventListener("click", () => {
      const date = input.value;
      if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || date < input.min || date > input.max) {
        message.textContent = "Choose a date within the available reminder range.";
        input.focus();
        return;
      }
      message.textContent = "";
      downloadPersonalICal(e, {date, allDay: true});
    });
    details.append(summary, label, button, note, message);
    return details;
  }
  function sessionPicker(e, selectedDate) {
    const details = text("details", "visit-picker");
    details.append(text("summary", "", "Choose a session"));
    const label = text("label", "", "Session");
    const select = document.createElement("select");
    select.className = "session-select";
    e.sessions.forEach((session, index) => {
      const option = text("option", "", session.label);
      option.value = String(index);
      select.append(option);
    });
    const preferred = e.sessions.findIndex(session => session.date === selectedDate);
    if (preferred >= 0) select.value = String(preferred);
    label.append(select);
    const add = text("button", "personal-download", "Add selected session (.ics)");
    add.type = "button";
    add.addEventListener("click", () => {
      const chosen = e.sessions[Number(select.value)];
      if (!chosen || !/^\d{8}T\d{6}Z$/.test(chosen.start_utc)) return;
      downloadPersonalICal(e, {
        date: chosen.date, startUtc: chosen.start_utc,
        endUtc: chosen.end_utc, allDay: false
      });
    });
    details.append(label, add);
    return details;
  }

  function card(e, selectedDate) {
    const article = text("article", "event-card");
    const selectedClosing = futureClosings.some(c =>
      c.origin_event_id === e.id && c.date === selectedDate);
    const tags = text("div", "tags");
    if (e.section === "top3") tags.append(text("span", "tag featured", "TOP PICK"));
    // Editorial badges communicate a distinction, not the source bucket or repeated schedule.
    if (e.kind === "closing" || e.kind === "future_closing" || selectedClosing)
      tags.append(text("span", "tag closing", "CLOSING DAY"));
    else if (e.last_chance) tags.append(text("span", "tag closing", e.last_open_day ? "LAST CHANCE BEFORE BREAK" : "LAST CHANCE"));
    else if (e.kind === "flexible" && selectedDate) tags.append(text("span", "tag", "ONGOING"));
    if (tags.childNodes.length) article.append(tags);
    article.append(text("h4", "", e.title));
    article.append(text("p", selectedClosing || e.kind === "closing" || e.kind === "future_closing"
      ? "when closing-date" : "when", selectedClosing
      ? "Closes " + formatDate(selectedDate) + " · " + (e.dates || "")
      : e.dates || e.schedule_note || "Confirm organizer's dates"));
    if (e.venue) article.append(text("p", "where", e.venue));
    if (e.description) article.append(text("p", "description", e.description));
    // Show concise price and booking essentials. Preserve the full source wording in
    // a disclosure when it contains additional information; never silently drop terms.
    const price = (e.price || "").trim();
    const booking = (e.booking || "").trim();
    const redundantFree = /^free\.?$/i.test(price) && /^free entry[;,. ]+no registration required\.?$/i.test(booking);
    const unknownPrice = /^(?:price (?:not published|not stated|not verified)|admission price not stated)/i.test(price);
    if (price && !unknownPrice) article.append(text("p", "price", price));
    if (redundantFree) article.append(text("p", "booking", "No registration required"));
    else if (booking || unknownPrice) {
      const details = text("details", "booking-details");
      details.append(text("summary", "", "Booking details"));
      if (unknownPrice) details.append(text("p", "booking", price));
      if (booking && booking.toLowerCase() !== price.toLowerCase()) details.append(text("p", "booking", booking));
      article.append(details);
    }
    const link = text("a", "official-link", "Event details");
    link.href = e.url;
    link.rel = "noopener noreferrer";
    link.target = "_blank";
    const actions = text("div", "event-actions");
    actions.append(link);
    if (e.ical_url && !(e.sessions && e.sessions.length > 1)) {
      const add = text("a", "event-ical-link", "Add to calendar");
      add.href = e.ical_url;
      add.download = "stockholm-guide-" + e.ical_url.split("/").pop();
      add.setAttribute("aria-label", "Download calendar entry for " + e.title);
      actions.append(add);
    }
    article.append(actions);
    if (e.sessions && e.sessions.length > 1) article.append(sessionPicker(e, selectedDate));
    else if (e.visit_window) article.append(visitPicker(e, selectedDate));
    else if (e.kind === "flexible") article.append(visitPicker({...e, visit_window: {start: guide.display_start || guide.window_start, end: guide.window_end}}));
    if (e.reminder_date && e.kind !== "closing") {
      const addClosing = text("button", "personal-download", e.last_open_day ? "Add last open day (.ics)" : "Add closing day (.ics)");
      addClosing.type = "button";
      addClosing.addEventListener("click", () => downloadPersonalICal({...e, title: (e.last_open_day ? "Last open day before break: " : "Closing reminder: ") + e.title}, {date: e.reminder_date, allDay: true}));
      addClosing.classList.add("closing-action");
      article.append(addClosing);
    }
    return article;
  }

  function display(container, rows, empty, selectedDate) {
    container.replaceChildren();
    if (!rows.length) container.append(text("p", "empty", empty));
    else for (const event of rows) container.append(card(event, selectedDate));
  }

  const addDays = (day, offset) => {
    const d = new Date(day + "T12:00:00Z");
    d.setUTCDate(d.getUTCDate() + offset);
    return d.toISOString().slice(0, 10);
  };
  const displayStart = guide.display_start || guide.window_start;
  function dateBounds() {
    if (scope === "day") return [selected, selected];
    if (scope === "today") return [today, today];
    if (scope === "weekend") {
      const weekday = new Date(today + "T12:00:00Z").getUTCDay();
      const saturday = addDays(today, weekday === 0 ? -1 : (6 - weekday));
      return [saturday, addDays(saturday, 1)];
    }
    return [scope === "all" ? guide.window_start : today > displayStart ? today : displayStart, guide.window_end];
  }
  function eventMatches(e, first, last) {
    if (first > last) return false;
    const inRange = day => day && day >= first && day <= last;
    if (inRange(e.date) || inRange(e.reminder_date) ||
        (e.sessions || []).some(s => inRange(s.date))) return true;
    if (futureClosings.some(c => !c.archive && c.origin_event_id === e.id && inRange(c.date))) return true;
    if (e.kind === "flexible" && e.range_start && e.range_end)
      return e.range_start <= last && e.range_end >= first;
    // Unbounded flexible experiences belong to broad discovery, not a confirmed day.
    return e.kind === "flexible" && !e.date && !e.range_start && ["all", "upcoming"].includes(scope);
  }
  function renderSelected() {
    const [first, last] = dateBounds();
    const day = first === last;
    const matches = filtered().filter(e => eventMatches(e, first, last));
    if (category === "all" && day) {
      for (const closing of futureClosings.filter(c => c.archive && c.date === first)) {
        if (![closing.title, closing.venue].join(" ").toLocaleLowerCase().includes(search)) continue;
        matches.push({...closing, kind: "future_closing", section: "historical_closing",
          last_chance: false, dates: "Closes " + formatDate(closing.date) +
          " · Last reviewed " + formatDate(closing.last_verified), ical_url: null});
      }
    }
    const label = day ? formatDate(first) : scope === "weekend" ? "This weekend" :
      scope === "all" ? "All dates in this edition" : "Upcoming events";
    const primary = day ? matches : matches.filter(e => e.kind === "event" || e.kind === "closing");
    const flexible = day ? [] : matches.filter(e => e.kind !== "event" && e.kind !== "closing");
    $("day-heading").textContent = label;
    $("results-label").textContent = day ? "EVENTS ON THIS DATE" : "EVENTS TO EXPLORE";
    $("day-count").textContent = primary.length + (primary.length === 1 ? " event" : " events");
    $("day-events").parentElement.hidden = primary.length === 0 && flexible.length > 0;
    display($("day-events"), primary, "No matching events. Try All dates or reset the filters.", day ? first : undefined);
    $("flexible-section").hidden = !flexible.length;
    display($("flexible-events"), flexible, "No matching ongoing experiences.", undefined);
    const categoryLabel = document.querySelector('[data-filter="' + category + '"]').textContent.trim();
    $("results-summary").textContent = matches.length + (matches.length === 1 ? " experience" : " experiences") +
      " · " + label + (category !== "all" ? " · " + categoryLabel : "") +
      (search ? " · Search: " + $("search").value.trim() : "");
    $("browse-date").value = day ? first : "";
    for (const button of document.querySelectorAll("[data-scope]"))
      button.setAttribute("aria-pressed", String(button.dataset.scope === scope));
    $("clear-filters").disabled = category === "all" && !search && scope === (today > guide.window_end ? "all" : "upcoming");
    for (const cell of document.querySelectorAll(".fc-daygrid-day[data-date]")) {
      const active = day && cell.dataset.date === first;
      cell.classList.toggle("selected-day", active);
      const button = cell.querySelector(".fc-daygrid-day-number");
      if (button) button.setAttribute("aria-pressed", String(active));
    }
  }

  function toCalendar(rows) {
    return rows.flatMap(e => {
      if (!e.date) return [];
      const dates = (e.sessions && e.sessions.length > 1)
        ? e.sessions.map((session, index) => ({date: session.date, time: session.time, id: e.id + "-" + index}))
        : [{date: e.date, time: e.time, id: e.id}];
      return dates.map(item => ({
        id: item.id,
        title: e.kind === "closing" ? "Closes · " + e.title : e.title,
        start: item.date + (e.kind === "event" && item.time ? "T" + item.time + ":00" : ""),
        allDay: !(e.kind === "event" && item.time),
        extendedProps: {
          originalDate: item.date,
          section: e.section,
          last_chance: e.last_chance,
          is_closing: e.kind === "closing",
          original: e
        }
      }));
    });
  }

  function calendarEntries() {
    const visible = filtered();
    const entries = toCalendar(visible);
    const visibleIds = new Set(visible.map(e => e.id));
    for (const e of visible.filter(e => e.reminder_date && e.kind !== "closing")) {
      entries.push({id: "reminder-" + e.id, title: (e.last_open_day ? "Last open day · " : "Closes · ") + e.title,
        start: e.reminder_date, allDay: true, extendedProps: {originalDate: e.reminder_date,
          section: e.section, last_chance: true, is_closing: true, original: e}});
    }
    for (const closing of futureClosings) {
      if (!closing.archive && !visibleIds.has(closing.origin_event_id)) continue;
      if (closing.archive && (category !== "all" ||
        ![closing.title, closing.venue].join(" ").toLocaleLowerCase().includes(search))) continue;
      entries.push({
        id: "closing-" + closing.id,
        title: "Closes · " + closing.title,
        start: closing.date,
        allDay: true,
        extendedProps: {
          originalDate: closing.date,
          section: "historical_closing",
          last_chance: false,
          is_closing: true,
          original: {dates: "Closing " + closing.date, venue: closing.venue}
        }
      });
    }
    return entries;
  }

  function renderLaterClosings() {
    const section = $("later-closings-section");
    const list = $("later-closing-list");
    if (!section || !list) return;
    const closings = futureClosings.filter(c => c.date >= today &&
      (category === "all" || (!c.archive &&
        filtered().some(e => e.id === c.origin_event_id))) &&
      [c.title, c.venue].join(" ").toLocaleLowerCase().includes(search));
    section.hidden = closings.length === 0;
    list.replaceChildren();
    for (const closing of closings) {
      const button = text("button", "later-closing-link");
      button.append(text("span", "later-closing-date", formatDate(closing.date)));
      button.append(text("span", "later-closing-title", closing.title));
      button.type = "button";
      button.setAttribute("aria-label", "Jump to exhibition closing: " +
        closing.title + ", " + formatDate(closing.date));
      button.addEventListener("click", () => {
        selectDay(closing.date, true);
        $("discovery-results").scrollIntoView({block: "start"});
      });
      list.append(button);
    }
  }

  let calendar = null;
  function selectDay(day, navigate = false) {
    selected = day;
    scope = "day";
    if (navigate && calendar) calendar.gotoDate(day);
    renderSelected();
  }
  if (window.FullCalendar && window.FullCalendar.Calendar) {
    calendar = new window.FullCalendar.Calendar($("fullcalendar"), {
      initialView: "dayGridMonth",
      initialDate: selected,
      firstDay: 1,
      timeZone: "Europe/Stockholm",
      height: "auto",
      fixedWeekCount: false,
      dayMaxEvents: 3,
      displayEventEnd: false,
      editable: false,
      selectable: false,
      eventOrder: "start,-duration,title",
      headerToolbar: { left: "prev,next today", center: "title", right: "" },
      buttonText: { today: "Today" },
      events: calendarEntries(),
      dateClick: info => selectDay(info.dateStr),
      eventClick: info => {
        info.jsEvent.preventDefault();
        selectDay(info.event.extendedProps.originalDate);
      },
      datesSet: info => {
        if (mode === "calendar" && scope === "day") {
          const first = info.view.currentStart.toISOString().slice(0, 10);
          const end = info.view.currentEnd.toISOString().slice(0, 10);
          if (selected < first || selected >= end) selected = today >= first && today < end ? today : first;
        }
        renderSelected();
      },
      dayCellDidMount: info => {
        const number = info.el.querySelector(".fc-daygrid-day-number");
        if (!number) return;
        const day = info.el.dataset.date || info.date.toISOString().slice(0, 10);
        number.setAttribute("role", "button");
        number.setAttribute("tabindex", "0");
        number.setAttribute("aria-label", "Show events on " + formatDate(day));
        number.addEventListener("click", event => { event.preventDefault(); event.stopPropagation(); selectDay(day); });
        number.addEventListener("keydown", event => {
          if (event.key === "Enter" || event.key === " ") { event.preventDefault(); selectDay(day); }
        });
      },
      eventClassNames: info => [
        info.event.extendedProps.section === "top3" ? "fc-top-pick" : "",
        info.event.extendedProps.last_chance ? "fc-last-chance" : "",
        info.event.extendedProps.is_closing ? "fc-expiry" : ""
      ].filter(Boolean),
      eventDidMount: info => {
        info.el.title = info.event.extendedProps.original.dates + " — " +
          info.event.extendedProps.original.venue;
      }
    });
    calendar.render();
  } else {
    // A blocked CDN must leave all useful dates and organizer links accessible.
    $("calendar-unavailable").hidden = false;

  }

  function refresh() {
    if (calendar) {
      calendar.removeAllEvents();
      calendar.addEventSource(calendarEntries());
    }
    renderSelected();
    renderLaterClosings();
    for (const button of document.querySelectorAll("[data-filter]")) {
      const active = category === button.dataset.filter;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
  }

  function revealResultsIfScrolled() {
    const results = $("discovery-results");
    const controls = $("discovery-controls");
    // When refining a long list, reveal its new beginning; do not jump if
    // the reader is already near the filters. Leave mobile month overview
    // visible until its explicit View matching events action is selected.
    if (mode === "calendar" && window.matchMedia("(max-width:850px)").matches) return;
    if (results.getBoundingClientRect().top < controls.getBoundingClientRect().bottom)
      results.scrollIntoView({block: "start", behavior: "auto"});
  }
  for (const button of document.querySelectorAll("[data-filter]")) {
    button.addEventListener("click", () => {
      category = button.dataset.filter;
      refresh();
      revealResultsIfScrolled();
    });
  }
  $("search").addEventListener("input", e => {
    search = e.target.value.trim().toLocaleLowerCase();
    refresh();
    revealResultsIfScrolled();
  });
  function refreshView() {
    $("discovery-layout").dataset.mode = mode;
    $("calendar-overview").hidden = mode !== "calendar";
    for (const button of document.querySelectorAll("[data-view]")) {
      const active = button.dataset.view === mode;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    }
    if (calendar && mode === "calendar") {
      calendar.updateSize();
      calendar.gotoDate(selected);
    }
    renderSelected();
  }
  for (const button of document.querySelectorAll("[data-view]")) {
    button.addEventListener("click", () => {
      mode = button.dataset.view;
      refreshView();
    });
  }
  for (const button of document.querySelectorAll("[data-scope]")) {
    button.addEventListener("click", () => {
      scope = button.dataset.scope;
      const [first] = dateBounds();
      selected = first;
      if (calendar && mode === "calendar") calendar.gotoDate(first);
      refresh();
      revealResultsIfScrolled();
    });
  }
  $("browse-date").addEventListener("change", event => {
    if (event.target.value) selectDay(event.target.value, true);
  });
  $("clear-filters").addEventListener("click", () => {
    category = "all"; search = ""; $("search").value = "";
    scope = today > guide.window_end ? "all" : "upcoming";
    selected = dateBounds()[0];
    if (calendar && mode === "calendar") calendar.gotoDate(selected);
    refresh();
    revealResultsIfScrolled();
  });
  $("view-results").addEventListener("click", () => {
    $("discovery-results").scrollIntoView({block: "start"});
  });
  document.querySelector(".subscription-jump").addEventListener("click", () => {
    $("subscription-settings").open = true;
  });
  const copySubscription = $("copy-subscription-url");
  if (copySubscription) {
    copySubscription.addEventListener("click", async () => {
      const status = $("copy-subscription-feedback");
      try {
        if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("Clipboard unavailable");
        await navigator.clipboard.writeText(guide.subscribe_url);
        status.textContent = "Feed URL copied. Paste it into your calendar app's subscription settings.";
      } catch (_) {
        // Avoid silent failure on browsers without Clipboard API permissions.
        status.textContent = "Copy this feed URL: " + guide.subscribe_url;
      }
    });
  }
  if (window.ResizeObserver) {
    new ResizeObserver(() => {
      document.documentElement.style.setProperty("--discovery-control-height", $("discovery-controls").offsetHeight + "px");
    }).observe($("discovery-controls"));
  }
  refresh();
  refreshView();
})();
