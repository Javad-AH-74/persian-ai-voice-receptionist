ALTER TABLE appointment_slots
    ADD CONSTRAINT appointment_slots_minimum_duration_check
    CHECK (ends_at - starts_at >= interval '2 hours') NOT VALID;

ALTER TABLE appointment_slots
    ADD CONSTRAINT appointment_slots_clinic_hours_check
    CHECK (
        (starts_at AT TIME ZONE 'Asia/Tehran')::date =
            (ends_at AT TIME ZONE 'Asia/Tehran')::date
        AND (starts_at AT TIME ZONE 'Asia/Tehran')::time >= time '11:00'
        AND (ends_at AT TIME ZONE 'Asia/Tehran')::time <= time '19:00'
    ) NOT VALID;
