# Fieldnote Studio booking demo

A dependency-free appointment booking demo for one consultant. It uses Python 3.10+ and SQLite; appointments are 30 minutes and times are displayed in Asia/Kolkata.

## Run

```sh
python3 server.py
```

Open <http://localhost:8000/> for the demo host screen and <http://localhost:8000/book/demo> for the client booking page. The app creates `data/bookings.sqlite` on first start and seeds three future slots once. SQLite storage remains in that file across restarts. Set `APPT_DB_PATH` to use a different database file, or `PORT` to change the port. No external services or credentials are required.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and cover booking persistence, invalid input, past/overlapping slots, one-time seeding, and concurrent double-booking.

This is intentionally a single-host demo: the host screen has no authentication. Do not expose it to the public internet with real client data.
