copy public.network_metrics (
    source_row_id, "timestamp", congestion, packet_loss,
    latency, jitter, router, network_target
)
from '/tmp/network_metrics.csv' with (format csv, header match);
