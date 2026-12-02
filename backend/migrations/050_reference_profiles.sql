CREATE TABLE reference_profiles (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    bench_code text NOT NULL,
    revision integer NOT NULL,
    profile_no integer NOT NULL CHECK (profile_no >= 1),
    status text NOT NULL DEFAULT 'candidate' CHECK (status IN ('candidate', 'active', 'retired')),
    created_by text NOT NULL,
    activated_by text,
    activated_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (bench_code, revision, profile_no),
    FOREIGN KEY (bench_code, revision) REFERENCES bench_fixtures(bench_code, revision),
    CHECK ((activated_by IS NULL) = (activated_at IS NULL))
);

CREATE UNIQUE INDEX reference_profiles_single_active
    ON reference_profiles(bench_code, revision) WHERE status = 'active';

CREATE TABLE profile_traces (
    profile_id bigint NOT NULL REFERENCES reference_profiles(id),
    trace_code text NOT NULL,
    batch_code text NOT NULL,
    rpm integer NOT NULL CHECK (rpm BETWEEN 1 AND 300),
    tension_n double precision NOT NULL CHECK (tension_n BETWEEN 1 AND 550),
    start_nm double precision NOT NULL CHECK (start_nm > 0 AND start_nm <= 5),
    steady_nm double precision NOT NULL CHECK (steady_nm > 0 AND steady_nm <= 5),
    ripple_nm double precision NOT NULL CHECK (ripple_nm > 0 AND ripple_nm <= 5),
    recorded_by text NOT NULL,
    PRIMARY KEY (profile_id, trace_code),
    CHECK (start_nm >= steady_nm),
    CHECK (ripple_nm < steady_nm)
);

CREATE TABLE holdout_traces (
    bench_code text NOT NULL,
    revision integer NOT NULL,
    batch_code text NOT NULL,
    trace_code text NOT NULL,
    rpm integer NOT NULL CHECK (rpm BETWEEN 1 AND 300),
    tension_n double precision NOT NULL CHECK (tension_n BETWEEN 1 AND 550),
    start_nm double precision NOT NULL CHECK (start_nm > 0 AND start_nm <= 5),
    steady_nm double precision NOT NULL CHECK (steady_nm > 0 AND steady_nm <= 5),
    ripple_nm double precision NOT NULL CHECK (ripple_nm > 0 AND ripple_nm <= 5),
    recorded_by text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (bench_code, revision, batch_code, trace_code),
    FOREIGN KEY (bench_code, revision) REFERENCES bench_fixtures(bench_code, revision),
    CHECK (start_nm >= steady_nm),
    CHECK (ripple_nm < steady_nm)
);

CREATE TABLE profile_validations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    profile_id bigint NOT NULL REFERENCES reference_profiles(id),
    baseline_profile_id bigint NOT NULL REFERENCES reference_profiles(id),
    candidate_digest text NOT NULL CHECK (length(candidate_digest) = 64),
    baseline_digest text NOT NULL CHECK (length(baseline_digest) = 64),
    holdout_digest text NOT NULL CHECK (length(holdout_digest) = 64),
    passed boolean NOT NULL,
    results jsonb NOT NULL,
    validated_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE torque_runs ADD COLUMN profile_id bigint REFERENCES reference_profiles(id);
ALTER TABLE torque_findings ADD COLUMN profile_id bigint REFERENCES reference_profiles(id);
ALTER TABLE torque_findings ADD COLUMN profile_no integer;

-- Carry a previously frozen reference set over as the first active profile.
INSERT INTO reference_profiles(bench_code, revision, profile_no, status, created_by, activated_by, activated_at)
SELECT f.bench_code, f.revision, 1, 'active', 'migration', COALESCE(f.frozen_by, 'migration'), f.frozen_at
FROM bench_fixtures f
WHERE f.frozen_at IS NOT NULL
  AND EXISTS (
      SELECT 1 FROM reference_traces r
      WHERE r.bench_code = f.bench_code AND r.revision = f.revision
  )
ON CONFLICT (bench_code, revision, profile_no) DO NOTHING;

INSERT INTO profile_traces(profile_id, trace_code, batch_code, rpm, tension_n, start_nm, steady_nm, ripple_nm, recorded_by)
SELECT p.id, r.trace_code, r.batch_code, r.rpm, r.tension_n, r.start_nm, r.steady_nm, r.ripple_nm, r.recorded_by
FROM reference_traces r
JOIN bench_fixtures f ON (f.bench_code, f.revision) = (r.bench_code, r.revision)
JOIN reference_profiles p
  ON (p.bench_code, p.revision, p.profile_no) = (r.bench_code, r.revision, 1)
WHERE f.frozen_at IS NOT NULL
ON CONFLICT (profile_id, trace_code) DO NOTHING;

-- Queued and historical runs without a profile are tied to the profile that was in service.
UPDATE torque_runs r
SET profile_id = p.id
FROM reference_profiles p
WHERE p.bench_code = r.bench_code AND p.revision = r.revision
  AND p.status = 'active' AND r.profile_id IS NULL;

UPDATE torque_findings f
SET profile_id = r.profile_id, profile_no = p.profile_no
FROM torque_runs r
JOIN reference_profiles p ON p.id = r.profile_id
WHERE f.run_code = r.code AND f.profile_id IS NULL;
