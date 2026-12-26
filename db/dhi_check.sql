WITH S AS (
    SELECT
        p.label,
        p.dispute_flag,
        round(
            (
                0.5 * count(c.case_id) / p.area_hectares
                + 0.3 * (NOT p.cadastral_verified)::int
                + 0.2 * ln(1 + p.owner_count)
            )::numeric,
            3
        ) AS score
    FROM land_parcels p
    LEFT JOIN court_cases c
        ON c.parcel_id = p.parcel_id AND c.status = 'PENDING'
    GROUP BY p.parcel_id
)
SELECT
    label,
    dispute_flag,
    score,
    sum(score) OVER () AS total
FROM S
ORDER BY label;
