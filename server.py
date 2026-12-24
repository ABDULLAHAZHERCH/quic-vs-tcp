import asyncio
import os
from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import StreamDataReceived

FILE_PATH = "testfile.bin"
CHUNK_SIZE = 65536  # 64 KB chunks

# --- QUIC SERVER (UDP Port 4433) ---
class QuicTransferProtocol(QuicConnectionProtocol):
    def quic_event_received(self, event):
        if isinstance(event, StreamDataReceived):
            cmd = event.data.decode("utf-8", errors="ignore").strip()
            if cmd == "START":
                asyncio.ensure_future(self.send_file(event.stream_id))

    async def send_file(self, stream_id):
        with open(FILE_PATH, "rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                self._quic.send_stream_data(stream_id, chunk, end_stream=False)
                self.transmit()
                await asyncio.sleep(0)  # Yield to event loop
        self._quic.send_stream_data(stream_id, b"", end_stream=True)
        self.transmit()

# --- TCP SERVER (TCP Port 4434) ---
async def handle_tcp(reader, writer):
    data = await reader.read(1024)
    if data.decode("utf-8", errors="ignore").strip() == "START":
        with open(FILE_PATH, "rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                writer.write(chunk)
                await writer.drain()
    writer.close()
    await writer.wait_closed()

async def main():
    # Start TCP server
    tcp_server = await asyncio.start_server(handle_tcp, "0.0.0.0", 4434)
    print("[SERVER] TCP listening on 0.0.0.0:4434")

    # Start QUIC server
    quic_config = QuicConfiguration(is_client=False)
    quic_config.load_cert_chain("cert.pem", "key.pem")
    await serve("0.0.0.0", 4433, configuration=quic_config, create_protocol=QuicTransferProtocol)
    print("[SERVER] QUIC listening on 0.0.0.0:4433 (UDP)")

    async with tcp_server:
        await tcp_server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
