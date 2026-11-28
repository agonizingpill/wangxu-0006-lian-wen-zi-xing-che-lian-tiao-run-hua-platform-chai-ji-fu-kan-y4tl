CREATE TABLE service_benches (
    code text PRIMARY KEY,
    bay text NOT NULL UNIQUE,
    latest_revision integer NOT NULL DEFAULT 0 CHECK (latest_revision >= 0),
    registered_by text NOT NULL,
    registered_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE bench_fixtures (
    bench_code text NOT NULL REFERENCES service_benches(code),
    revision integer NOT NULL CHECK (revision >= 1),
    fixture_serial text NOT NULL,
    target_rpm integer NOT NULL CHECK (target_rpm BETWEEN 15 AND 200),
    tension_low_n double precision NOT NULL CHECK (tension_low_n BETWEEN 10 AND 500),
    tension_high_n double precision NOT NULL CHECK (tension_high_n BETWEEN 10 AND 500),
    frozen_at timestamptz,
    frozen_by text,
    created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (bench_code,revision),
    CHECK (tension_low_n < tension_high_n),
    CHECK ((frozen_by IS NULL) = (frozen_at IS NULL))
);
