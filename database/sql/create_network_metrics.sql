create table public.network_metrics (
    source_row_id integer primary key,
    "timestamp" timestamp(0) without time zone not null,
    congestion numeric not null,
    packet_loss numeric not null,
    latency numeric not null,
    jitter numeric not null,
    router text not null,
    network_target text not null
);
