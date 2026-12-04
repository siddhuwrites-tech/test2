import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import server


class BookingTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = str(Path(self.temp_dir.name) / "test.sqlite")
        server.initialize_database(self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def future_start(self, days=4, hours=3):
        value = datetime.now(timezone.utc) + timedelta(days=days, hours=hours)
        return value.replace(minute=0, second=0, microsecond=0).isoformat()

    def test_booking_persists_and_removes_slot_from_availability(self):
        slot_id = server.create_slot(self.db_path, self.future_start())
        booking_id = server.create_booking(self.db_path, slot_id, "Riya Patel", "riya@example.com")
        self.assertGreater(booking_id, 0)
        server.initialize_database(self.db_path)
        self.assertNotIn(slot_id, [slot["id"] for slot in server.available_slots(self.db_path)])
        self.assertEqual("Riya Patel", server.host_data(self.db_path)[-1]["name"])

    def test_rejects_missing_or_invalid_booking_fields(self):
        slot_id = server.create_slot(self.db_path, self.future_start())
        invalid = [("", "person@example.com"), ("Name", "not-an-email"), ("Name", "")]
        for name, email in invalid:
            with self.subTest(name=name, email=email):
                with self.assertRaises(ValueError):
                    server.create_booking(self.db_path, slot_id, name, email)

    def test_accepts_javascript_utc_timestamp(self):
        timestamp = self.future_start().replace("+00:00", "Z")
        slot_id = server.create_slot(self.db_path, timestamp)
        self.assertIn(slot_id, [slot["id"] for slot in server.available_slots(self.db_path)])

    def test_rejects_past_slots_and_overlapping_or_duplicate_slots(self):
        with self.assertRaisesRegex(ValueError, "future"):
            server.create_slot(self.db_path, (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat())
        start = self.future_start()
        server.create_slot(self.db_path, start)
        with self.assertRaises(server.SlotConflict):
            server.create_slot(self.db_path, start)
        overlap = (datetime.fromisoformat(start) + timedelta(minutes=15)).isoformat()
        with self.assertRaises(server.SlotConflict):
            server.create_slot(self.db_path, overlap)

    def test_only_one_simultaneous_booking_succeeds(self):
        slot_id = server.create_slot(self.db_path, self.future_start())
        barrier = threading.Barrier(2)

        def attempt(name):
            barrier.wait()
            try:
                return server.create_booking(self.db_path, slot_id, name, f"{name.lower()}@example.com")
            except server.SlotConflict:
                return "conflict"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(attempt, ["One", "Two"]))
        self.assertEqual(1, sum(result != "conflict" for result in results))
        self.assertEqual(1, sum(result == "conflict" for result in results))

    def test_seed_runs_once_and_is_persistent(self):
        first = server.host_data(self.db_path)
        server.initialize_database(self.db_path)
        self.assertGreaterEqual(len(first), 3)
        self.assertEqual(len(first), len(server.host_data(self.db_path)))


if __name__ == "__main__":
    unittest.main()
