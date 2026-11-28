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

Create three 30-minute slots per day for seven days. `--start-date` is Gregorian and slots use the configured `Asia/Tehran` timezone:

```bash
python -m src.database.cli seed \
  --start-date 2026-12-01 \
  --days 7 \
  --times 09:00 10:00 11:00 \
  --duration 30
```

Running the same command again is safe; duplicate start times are ignored.

## Return three real available times

```bash
python -m src.database.cli availability --limit 3
```

The agent must read only these database results. It must never invent availability.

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

## Database guarantees

- Iranian mobile numbers are normalized before persistence.
- Patient phone numbers are unique.
- Slot start times are unique.
- Availability is indexed by future start time.
- Booking uses an atomic conditional slot update inside the same transaction as appointment creation.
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
