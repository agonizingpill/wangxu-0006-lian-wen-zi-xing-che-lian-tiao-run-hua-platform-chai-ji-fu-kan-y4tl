"""Prepare two workshop benches with separate reference coverage."""
from random import Random

from domain.profile_book import register_initial_profile


def demo_traces():
    random = Random(60213)
    for index in range(48):
        steady = .32 + random.uniform(-.034, .034)
        yield (
            "BENCH-T4", 1, f"TRACE-{index + 1:03}", f"CLEAN-{index // 24 + 1}",
            65 + random.randrange(-2, 3), 95 + random.uniform(-7, 7),
            steady + .13 + random.uniform(-.025, .025), steady, .044 + random.uniform(-.006, .006),
            "demo-seed",
        )


def demo_holdout_traces():
    random = Random(73119)
    for index in range(16):
        steady = .32 + random.uniform(-.034, .034)
        yield (
            "BENCH-T4", 1, f"HOLD-{index + 1:03}", f"HOLDOUT-{index // 8 + 1}",
            65 + random.randrange(-2, 3), 95 + random.uniform(-7, 7),
            steady + .13 + random.uniform(-.025, .025), steady, .044 + random.uniform(-.006, .006),
            "demo-seed",
        )


def seed(conn):
    conn.execute(
        """
        INSERT INTO service_benches(code,bay,latest_revision,registered_by) VALUES
            ('BENCH-T4','衡川修车合作社北间',1,'demo-seed'),
            ('BENCH-T7','衡川修车合作社南间',1,'demo-seed')
        ON CONFLICT (code) DO NOTHING
        """
    )
    conn.execute(
        """
        INSERT INTO bench_fixtures(bench_code,revision,fixture_serial,target_rpm,tension_low_n,
            tension_high_n,frozen_at,frozen_by,created_by)
        VALUES ('BENCH-T4',1,'CLAMP-850',65,70,115,'2026-11-20T01:30:00Z','demo-seed','demo-seed'),
               ('BENCH-T7',1,'CLAMP-872',68,70,120,NULL,NULL,'demo-seed')
        ON CONFLICT (bench_code,revision) DO NOTHING
        """
    )
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO reference_traces(bench_code,revision,trace_code,batch_code,rpm,tension_n,start_nm,
                steady_nm,ripple_nm,recorded_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (bench_code,revision,trace_code) DO NOTHING
            """,
            demo_traces(),
        )
    seed_profile(conn)
    with conn.cursor() as cursor:
        cursor.executemany(
            """
            INSERT INTO holdout_traces(bench_code,revision,trace_code,batch_code,rpm,tension_n,start_nm,
                steady_nm,ripple_nm,recorded_by)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (bench_code,revision,batch_code,trace_code) DO NOTHING
            """,
            demo_holdout_traces(),
        )


def seed_profile(conn):
    """Expose the seeded frozen reference set as the first active profile."""
    frozen = conn.execute(
        "SELECT * FROM bench_fixtures WHERE bench_code='BENCH-T4' AND revision=1"
    ).fetchone()
    if frozen is None or frozen["frozen_at"] is None:
        return
    existing = conn.execute(
        "SELECT 1 FROM reference_profiles WHERE bench_code='BENCH-T4' AND revision=1 AND profile_no=1"
    ).fetchone()
    if existing is not None:
        return
    traces = conn.execute(
        """
        SELECT trace_code,batch_code,rpm,tension_n,start_nm,steady_nm,ripple_nm,recorded_by
        FROM reference_traces WHERE bench_code='BENCH-T4' AND revision=1
        """
    ).fetchall()
    register_initial_profile(conn, "BENCH-T4", 1, "demo-seed", frozen["frozen_at"], traces)
