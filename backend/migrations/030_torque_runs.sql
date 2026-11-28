CREATE TABLE torque_runs (
    code text PRIMARY KEY,
    bench_code text NOT NULL,
    revision integer NOT NULL,
    lubricant_batch text NOT NULL,
    rpm integer NOT NULL CHECK (rpm BETWEEN 1 AND 300),
    tension_n double precision NOT NULL CHECK (tension_n BETWEEN 1 AND 550),
    start_nm double precision NOT NULL CHECK (start_nm > 0 AND start_nm <= 5),
    steady_nm double precision NOT NULL CHECK (steady_nm > 0 AND steady_nm <= 5),
    ripple_nm double precision NOT NULL CHECK (ripple_nm > 0 AND ripple_nm <= 5),
    phase text NOT NULL DEFAULT 'queued' CHECK (phase IN ('queued','routine','tear_down','reviewed','sealed')),
    job_id bigint NOT NULL UNIQUE REFERENCES jobs(id),
    recorded_by text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (bench_code,revision) REFERENCES bench_fixtures(bench_code,revision),
    CHECK (start_nm >= steady_nm),
    CHECK (ripple_nm < steady_nm)
);
CREATE INDEX torque_runs_fixture_order ON torque_runs(bench_code,revision,recorded_at DESC);

CREATE TABLE torque_findings (
    run_code text PRIMARY KEY REFERENCES torque_runs(code),
    novelty_margin double precision NOT NULL,
    active_traces integer NOT NULL CHECK (active_traces >= 24),
    profile_digest text NOT NULL CHECK (length(profile_digest) = 64),
    created_at timestamptz NOT NULL DEFAULT now()
);
