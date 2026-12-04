const timezone = 'Asia/Kolkata';
const dateTime = new Intl.DateTimeFormat('en-IN', { timeZone: timezone, weekday: 'short', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true });
const link = `${location.origin}/book/demo`;
document.querySelector('#booking-link').textContent = link;

function showMessage(element, message, success = false) {
  element.textContent = message;
  element.classList.toggle('success', success);
}

async function loadSchedule() {
  const list = document.querySelector('#host-list');
  try {
    const response = await fetch('/api/host');
    if (!response.ok) throw new Error('Could not load your schedule. Please refresh.');
    const slots = await response.json();
    document.querySelector('#slot-count').textContent = String(slots.length);
    list.replaceChildren();
    if (!slots.length) {
      list.innerHTML = '<p class="muted">No slots yet. Add a time above to get started.</p>';
      return;
    }
    for (const slot of slots) {
      const item = document.createElement('article');
      item.className = 'host-item';
      const details = document.createElement('div');
      details.className = 'host-item-main';
      const date = document.createElement('div');
      date.className = 'host-date';
      date.textContent = dateTime.format(new Date(slot.starts_at));
      details.append(date);
      if (slot.name) {
        const client = document.createElement('div');
        client.className = 'host-client';
        client.textContent = `${slot.name} · ${slot.email}`;
        details.append(client);
      }
      const status = document.createElement('span');
      status.className = `host-status${slot.name ? ' booked' : ''}`;
      status.textContent = slot.name ? 'Booked' : 'Available';
      item.append(details, status);
      list.append(item);
    }
  } catch (error) {
    list.replaceChildren();
    const message = document.createElement('p');
    message.className = 'muted';
    message.textContent = error.message;
    list.append(message);
  }
}

document.querySelector('#copy-link').addEventListener('click', async (event) => {
  const button = event.currentTarget;
  try {
    await navigator.clipboard.writeText(link);
    button.textContent = 'Copied!';
    setTimeout(() => { button.textContent = 'Copy link'; }, 1800);
  } catch {
    button.textContent = 'Copy unavailable';
    setTimeout(() => { button.textContent = 'Copy link'; }, 1800);
  }
});

document.querySelector('#slot-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const button = form.querySelector('button');
  const message = document.querySelector('#slot-message');
  const localValue = form.elements.starts_at.value;
  if (!localValue) return;
  button.disabled = true;
  showMessage(message, 'Adding your time…');
  try {
    const startsAt = new Date(`${localValue}:00+05:30`).toISOString();
    const response = await fetch('/api/slots', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ starts_at: startsAt }) });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'Could not add that time.');
    form.reset();
    showMessage(message, 'Your 30-minute slot is available.', true);
    await loadSchedule();
  } catch (error) {
    showMessage(message, error.message || 'Could not add that time.');
  } finally {
    button.disabled = false;
  }
});

loadSchedule();
