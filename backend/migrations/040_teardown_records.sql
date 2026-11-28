CREATE TABLE bench_teardowns (
    run_code text PRIMARY KEY REFERENCES torque_runs(code),
    tag text NOT NULL UNIQUE,
    witness_mark text NOT NULL,
    bearing_play_um double precision NOT NULL CHECK (bearing_play_um BETWEEN 0 AND 1000),
    race_dry boolean NOT NULL,
    observation text NOT NULL CHECK (char_length(observation) >= 8),
    likely_cause text NOT NULL CHECK (likely_cause IN ('bearing_play','dry_race','surface_mark','source_unconfirmed')),
    inspected_by text NOT NULL,
    inspected_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sealed_run_packets (
    run_code text PRIMARY KEY REFERENCES bench_teardowns(run_code),
    bag_serial text NOT NULL UNIQUE,
    sealed_by text NOT NULL,
    sealed_at timestamptz NOT NULL DEFAULT now()
);
