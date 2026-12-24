import asyncio
import csv
import ssl
import sys
import time
from aioquic.asyncio import connect, QuicConnectionProtocol
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamDataReceived

INTERVAL = 0.5  # Log goodput every 0.5 seconds

class GoodputLogger:
    def __init__(self, filename):
        self.filename = filename
        self.start_time = time.time()
        self.last_log = self.start_time
        self.bytes_interval = 0
        self.total_bytes = 0
        self.rows = []

    def add_bytes(self, n):
        self.bytes_interval += n
        self.total_bytes += n
        now = time.time()
        if now - self.last_log >= INTERVAL:
            elapsed = now - self.start_time
            mbps = (self.bytes_interval * 8) / ((now - self.last_log) * 1_000_000)
            self.rows.append([round(elapsed, 2), round(mbps, 3), self.total_bytes])
            print(f"[{elapsed:5.2f}s] Goodput: {mbps:6.2f} Mbps | Total: {self.total_bytes / 1e6:.2f} MB")
            self.bytes_interval = 0
            self.last_log = now

    def save(self):
        with open(self.filename, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["time_sec", "goodput_mbps", "total_bytes"])
            writer.writerows(self.rows)
        print(f"Saved log to {self.filename}")

# --- TCP CLIENT ---
async def run_tcp(host, out_file):
    logger = GoodputLogger(out_file)
    try:
        reader, writer = await asyncio.open_connection(host, 4434)
        writer.write(b"START")
        await writer.drain()
        while True:
            data = await asyncio.wait_for(reader.read(65536), timeout=5.0)
            if not data:
                break
            logger.add_bytes(len(data))
        writer.close()
        await writer.wait_closed()
    except Exception as e:
        print(f"[TCP ERROR/DROP]: {e}")
    finally:
        logger.save()

# --- QUIC CLIENT ---
class QuicClientProtocol(QuicConnectionProtocol):
    def __init__(self, *args, logger=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.logger = logger
        self.done = asyncio.Event()

    def quic_event_received(self, event):
        if isinstance(event, StreamDataReceived):
            self.logger.add_bytes(len(event.data))
            if event.end_stream:
                self.done.set()

async def run_quic(host, out_file):
    logger = GoodputLogger(out_file)
    config = QuicConfiguration(is_client=True)
    config.verify_mode = ssl.CERT_NONE  # Accept self-signed cert
    try:
        async with connect(host, 4433, configuration=config, create_protocol=lambda *a, **kw: QuicClientProtocol(*a, logger=logger, **kw)) as protocol:
            stream_id = protocol._quic.get_next_available_stream_id()
            protocol._quic.send_stream_data(stream_id, b"START", end_stream=True)
            protocol.transmit()
            await asyncio.wait_for(protocol.done.wait(), timeout=90.0)
    except Exception as e:
        print(f"[QUIC ERROR/DROP]: {e}")
    finally:
        logger.save()

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python client.py <tcp|quic> <imac_ip> <scenario_name>")
        sys.exit(1)
    proto, host, name = sys.argv[1].lower(), sys.argv[2], sys.argv[3]
    out_file = f"{proto}_{name}.csv"
    if proto == "tcp":
        asyncio.run(run_tcp(host, out_file))
    elif proto == "quic":
        asyncio.run(run_quic(host, out_file))
