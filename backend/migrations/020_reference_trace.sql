CREATE TABLE reference_traces (
    bench_code text NOT NULL,
    revision integer NOT NULL,
    trace_code text NOT NULL,
    batch_code text NOT NULL,
    rpm integer NOT NULL CHECK (rpm BETWEEN 1 AND 300),
    tension_n double precision NOT NULL CHECK (tension_n BETWEEN 1 AND 550),
    start_nm double precision NOT NULL CHECK (start_nm > 0 AND start_nm <= 5),
    steady_nm double precision NOT NULL CHECK (steady_nm > 0 AND steady_nm <= 5),
    ripple_nm double precision NOT NULL CHECK (ripple_nm > 0 AND ripple_nm <= 5),
    recorded_by text NOT NULL,
    PRIMARY KEY (bench_code,revision,trace_code),
    FOREIGN KEY (bench_code,revision) REFERENCES bench_fixtures(bench_code,revision),
    CHECK (start_nm >= steady_nm),
    CHECK (ripple_nm < steady_nm)
);
