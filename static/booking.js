const timezone = 'Asia/Kolkata';
const dayFormat = new Intl.DateTimeFormat('en-IN', { timeZone: timezone, weekday: 'long', day: 'numeric', month: 'long' });
const timeFormat = new Intl.DateTimeFormat('en-IN', { timeZone: timezone, hour: 'numeric', minute: '2-digit', hour12: true });
let selectedSlot = null;
let slots = [];
const list = document.querySelector('#slot-list');
const form = document.querySelector('#booking-form');
const confirmation = document.querySelector('#confirmation');
const message = document.querySelector('#booking-message');

function setMessage(text) {
  message.textContent = text;
}

function renderSlots() {
  list.replaceChildren();
  if (!slots.length) {
    const empty = document.createElement('p');
    empty.className = 'muted';
    empty.textContent = 'There are no available times right now. Please check back soon.';
    list.append(empty);
    return;
  }
  const groups = new Map();
  for (const slot of slots) {
    const day = dayFormat.format(new Date(slot.starts_at));
    if (!groups.has(day)) groups.set(day, []);
    groups.get(day).push(slot);
  }
  for (const [day, daySlots] of groups) {
    const section = document.createElement('section');
    section.className = 'day-group';
    const heading = document.createElement('h3');
    heading.className = 'day-heading';
    heading.textContent = day;
    const buttons = document.createElement('div');
    buttons.className = 'day-slots';
    for (const slot of daySlots) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = `time-button${selectedSlot?.id === slot.id ? ' selected' : ''}`;
      button.textContent = timeFormat.format(new Date(slot.starts_at));
      button.setAttribute('aria-pressed', String(selectedSlot?.id === slot.id));
      button.addEventListener('click', () => selectSlot(slot));
      buttons.append(button);
    }
    section.append(heading, buttons);
    list.append(section);
  }
}

function selectSlot(slot) {
  selectedSlot = slot;
  document.querySelector('#selected-slot').textContent = `${dayFormat.format(new Date(slot.starts_at))} · ${timeFormat.format(new Date(slot.starts_at))} · Asia/Kolkata`;
  form.hidden = false;
  confirmation.hidden = true;
  setMessage('');
  renderSlots();
  form.querySelector('input').focus();
}

async function loadSlots() {
  list.replaceChildren();
  const loading = document.createElement('p');
  loading.className = 'muted';
  loading.textContent = 'Finding available times…';
  list.append(loading);
  try {
    const response = await fetch('/api/slots');
    if (!response.ok) throw new Error('Could not load available times. Refresh to try again.');
    slots = await response.json();
    renderSlots();
  } catch (error) {
    list.replaceChildren();
    const failure = document.createElement('p');
    failure.className = 'muted';
    failure.textContent = error.message;
    list.append(failure);
  }
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (!selectedSlot || !form.reportValidity()) return;
  const button = form.querySelector('button');
  button.disabled = true;
  setMessage('Confirming your appointment…');
  try {
    const response = await fetch('/api/bookings', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ slot_id: selectedSlot.id, name: form.elements.name.value, email: form.elements.email.value }) });
    const result = await response.json();
    if (!response.ok) {
      if (response.status === 409) {
        setMessage(result.error);
        selectedSlot = null;
        form.hidden = true;
        await loadSlots();
        list.scrollIntoView({ behavior: 'smooth', block: 'center' });
        return;
      }
      throw new Error(result.error || 'Could not book that time. Please try again.');
    }
    confirmation.replaceChildren();
    setMessage('');
    const mark = document.createElement('div');
    mark.className = 'confirmation-mark';
    mark.textContent = '✓';
    const heading = document.createElement('h3');
    heading.textContent = "You're all set.";
    const details = document.createElement('p');
    details.append('Your 30-minute conversation is booked for ');
    const time = document.createElement('strong');
    time.textContent = `${dayFormat.format(new Date(selectedSlot.starts_at))} at ${timeFormat.format(new Date(selectedSlot.starts_at))} (Asia/Kolkata)`;
    details.append(time, '.');
    const note = document.createElement('p');
    note.textContent = `Confirmation for ${form.elements.name.value.trim()} · ${form.elements.email.value.trim()}`;
    const back = document.createElement('a');
    back.href = '/book/demo';
    back.textContent = 'Choose another time';
    confirmation.append(mark, heading, details, note, back);
    confirmation.hidden = false;
    form.hidden = true;
    list.hidden = true;
  } catch (error) {
    setMessage(error.message || 'Could not book that time. Please try again.');
  } finally {
    button.disabled = false;
  }
});

loadSlots();
