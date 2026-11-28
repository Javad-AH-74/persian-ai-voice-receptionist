CREATE TABLE patients (
    id bigserial PRIMARY KEY,
    full_name text NOT NULL CHECK (char_length(full_name) BETWEEN 2 AND 120),
    phone varchar(16) NOT NULL UNIQUE CHECK (phone ~ '^09[0-9]{9}$'),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE appointment_slots (
    id bigserial PRIMARY KEY,
    starts_at timestamptz NOT NULL UNIQUE,
    ends_at timestamptz NOT NULL,
    status text NOT NULL DEFAULT 'available'
        CHECK (status IN ('available', 'booked', 'blocked')),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (ends_at > starts_at)
);

CREATE INDEX appointment_slots_available_start_idx
    ON appointment_slots (starts_at)
    WHERE status = 'available';

CREATE TABLE appointments (
    id bigserial PRIMARY KEY,
    patient_id bigint NOT NULL REFERENCES patients(id),
    slot_id bigint NOT NULL REFERENCES appointment_slots(id),
    status text NOT NULL DEFAULT 'booked'
        CHECK (status IN ('booked', 'cancelled', 'completed', 'no_show')),
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    cancelled_at timestamptz,
    notes text CHECK (notes IS NULL OR char_length(notes) <= 1000),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL))
);

CREATE UNIQUE INDEX appointments_one_active_booking_per_slot_idx
    ON appointments (slot_id)
    WHERE status = 'booked';

CREATE INDEX appointments_patient_idx ON appointments (patient_id, confirmed_at DESC);
