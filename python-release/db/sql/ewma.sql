with recursive measurements as (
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
series_values as (
    select series, array_agg(value::double precision order by position) as values
    from numbered
    group by series
),
levels as (
    select series, 1 as position, values[1] as level
    from series_values
    union all
    select levels.series, levels.position + 1,
        case
            when values[levels.position + 1] is null then levels.level
            when levels.level is null then values[levels.position + 1]
            else %(alpha)s::double precision * values[levels.position + 1]
                + (1 - %(alpha)s::double precision) * levels.level
        end
    from levels
    join series_values on series_values.series = levels.series
    where levels.position < cardinality(values)
),
history as (
    select numbered.*,
        lag(level) over (partition by series order by position) as previous_level
    from numbered
    join levels using (series, position)
),
bounds as (
    select *,
        case when spread = 0 then history_mean else previous_level::numeric end as baseline,
        %(threshold)s::numeric * spread as radius
    from history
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
