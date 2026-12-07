# Day 4 — PostgreSQL patients and transactional appointment booking

Day 4 adds the persistent appointment layer: PostgreSQL, patient records, real appointment slots, availability search, and atomic booking. The booking transaction changes a slot from `available` to `booked` only once, so concurrent callers cannot reserve the same slot.

## Start PostgreSQL

Docker Desktop must be running:

```bash
cd /Users/javad/Desktop/AI_Voice_Receptionist
docker compose up -d postgres
```

The development database listens only on `127.0.0.1:5432`. Change the credentials before any real deployment.

## Install and migrate

```bash
source .venv/bin/activate
python -m pip install -r requirements-day4.txt
python -m src.database.cli migrate
```

The default local connection is:

```bash
export DATABASE_URL="postgresql://receptionist:receptionist@127.0.0.1:5432/voice_receptionist"
```

## Create appointment slots

Create consecutive two-hour slots every day from 11:00 through 19:00. `--start-date` uses the Persian (Jalali) calendar and slots use the configured `Asia/Tehran` timezone:

```bash
python -m src.database.cli seed \
  --start-date 1405-09-15 \
  --days 7 \
  --duration 120
```

This creates 11:00–13:00, 13:00–15:00, 15:00–17:00, and 17:00–19:00 slots for each day. Persian digits and `/` separators are also accepted, for example `۱۴۰۵/۰۹/۱۵`.

Appointments must last at least two hours. To create longer consecutive appointments, increase `--duration`; for example, `--duration 240` creates 11:00–15:00 and 15:00–19:00 slots. No appointment may extend past 19:00. Running the same command again is safe. An existing unbooked slot at the same start time is refreshed to the requested duration; booked rows are never changed.

Legacy short or out-of-hours rows are preserved in the database but excluded from availability results.

## Return three real available times

```bash
python -m src.database.cli availability --limit 3
```

Optional ranges also use Jalali datetimes, for example:

```bash
python -m src.database.cli availability \
  --from-time 1405-09-15T11:00 \
  --until-time 1405-09-16T19:00 \
  --limit 8
```

The output uses Jalali dates. The agent must read only these database results and must never invent availability.

## Book only after explicit confirmation

```bash
python -m src.database.cli book \
  --slot-id 2 \
  --name "علی محمدی" \
  --phone "۰۹۱۲۱۲۳۴۵۶۷" \
  --confirm
```

Replace `2` with an ID returned by the availability command.

Without `--confirm`, no database write occurs. If another caller already claimed the slot, the transaction fails with a booking conflict and the caller must be offered fresh availability.

## Cancel an appointment

Use the appointment ID returned by the booking command and the same patient's phone number:

```bash
python -m src.database.cli cancel \
  --appointment-id 12 \
  --phone "۰۹۱۲۱۲۳۴۵۶۷" \
  --confirm
```

Cancellation changes the appointment status to `cancelled`, records the cancellation time, and releases the old slot back to availability in one transaction. The command fails without `--confirm`, when the phone does not own the appointment, or when the appointment is no longer booked.

## Reschedule an appointment

First list availability and choose a new slot ID, then run:

```bash
python -m src.database.cli reschedule \
  --appointment-id 12 \
  --new-slot-id 25 \
  --phone "۰۹۱۲۱۲۳۴۵۶۷" \
  --confirm
```

Rescheduling atomically claims the new future slot, moves the appointment, and releases the old slot. If the new slot was already taken, no part of the appointment is changed.

## Database guarantees

- Iranian mobile numbers are normalized before persistence.
- Patient phone numbers are unique.
- Slot start times are unique.
- Appointment slots are at least two hours and remain within 11:00–19:00 Tehran time.
- CLI dates and displayed appointment times use the Persian calendar.
- Availability is indexed by future start time.
- Booking uses an atomic conditional slot update inside the same transaction as appointment creation.
- Cancellation and rescheduling require explicit confirmation and matching patient phone ownership.
- Rescheduling claims the new slot and releases the old slot in one transaction.
- A partial unique index provides a second database-level defense against double booking.
- All timestamps are timezone-aware PostgreSQL `timestamptz` values.

## Tests

Unit tests do not require Docker:

```bash
python -m unittest discover -v
```

Run the real PostgreSQL integration test with:

```bash
TEST_DATABASE_URL="$DATABASE_URL" python -m unittest tests.test_database_integration -v
```

Stop the development database without deleting its volume:

```bash
docker compose stop postgres
```
