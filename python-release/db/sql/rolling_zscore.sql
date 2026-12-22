with measurements as (
    {measurements}
),
numbered as (
    select *,
        row_number() over (partition by series order by "timestamp", source_row_id)::integer as position,
        count(value) over past as history_count,
        avg(value) over past as history_mean,
        stddev_samp(value) over past as spread
    from measurements
    window past as (
        partition by series order by "timestamp", source_row_id
        rows between %(window)s preceding and 1 preceding
    )
),
bounds as (
    select *, history_mean as baseline,
        %(threshold)s::numeric * spread as radius
    from numbered
),
limits as (
    select *,
        case when history_count = %(window)s then baseline - radius end as lower_bound,
        case when history_count = %(window)s then baseline + radius end as upper_bound,
        case when value is null then 'missing'
             when position <= %(window)s then 'warmup'
             when history_count < %(window)s then 'gap'
        end as reason
    from bounds
)
select source_row_id, "timestamp", series, value, history_count,
    case when history_count = %(window)s then baseline end as baseline,
    lower_bound, upper_bound, reason,
    case when reason is null then
        (lower_bound is not null and value < lower_bound)
        or (upper_bound is not null and value > upper_bound)
    end as is_anomaly
from limits
order by series, "timestamp", source_row_id
