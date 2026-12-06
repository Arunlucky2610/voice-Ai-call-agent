import asyncio
from dataclasses import dataclass
import logging
import struct
from typing import Dict, Optional, Tuple

logger = logging.getLogger(__name__)

RTP_HEADER_SIZE = 12
SERVER_RTP_SSRC = 0x56504149  # "VPAI" distinct from Asterisk's SSRC


@dataclass
class RtpPacketInfo:
    version: int
    payload_type: int
    sequence_number: int
    timestamp: int
    ssrc: int
    payload: bytes


def parse_rtp_packet(data: bytes) -> Optional[RtpPacketInfo]:
    """Parse a standard 12-byte RTP header + PCM payload."""
    if len(data) < RTP_HEADER_SIZE:
        return None
    b0, b1, seq, ts, ssrc = struct.unpack("!BBHII", data[:RTP_HEADER_SIZE])
    version = (b0 >> 6) & 0x03
    csrc_count = b0 & 0x0F
    has_extension = bool((b0 >> 4) & 0x01)
    payload_type = b1 & 0x7F

    offset = RTP_HEADER_SIZE + (csrc_count * 4)
    if has_extension and len(data) >= offset + 4:
        _, ext_len_words = struct.unpack("!HH", data[offset : offset + 4])
        offset += 4 + (ext_len_words * 4)

    if offset > len(data):
        return None

    return RtpPacketInfo(
        version=version,
        payload_type=payload_type,
        sequence_number=seq,
        timestamp=ts,
        ssrc=ssrc,
        payload=data[offset:],
    )


def build_rtp_packet(
    payload_type: int,
    sequence_number: int,
    timestamp: int,
    ssrc: int,
    payload: bytes,
) -> bytes:
    """Build a standard 12-byte RTP v2 header + PCM payload."""
    header = struct.pack(
        "!BBHII",
        0x80,
        payload_type & 0x7F,
        sequence_number & 0xFFFF,
        timestamp & 0xFFFFFFFF,
        ssrc & 0xFFFFFFFF,
    )
    return header + payload


class _RtpEchoProtocol(asyncio.DatagramProtocol):
    def __init__(self, server: "RtpEchoBridgeServer") -> None:
        self.server = server
        self.transport: Optional[asyncio.DatagramTransport] = None
        # Per-peer monotonic RTP sequence & timestamp state
        self._peer_state: Dict[Tuple[str, int], Tuple[int, int]] = {}

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]
        logger.info(
            "UDP RTP Echo Server listening on %s:%s",
            self.server.listen_host,
            self.server.listen_port,
        )

    def datagram_received(self, data: bytes, addr: Tuple[str, int]) -> None:
        parsed = parse_rtp_packet(data)
        if not parsed:
            return

        self.server.packets_received += 1
        self.server.bytes_received += len(parsed.payload)
        self.server.last_peer = f"{addr[0]}:{addr[1]}"
        self.server.last_payload_type = parsed.payload_type

        if self.server.echo_enabled and self.transport is not None:
            seq, ts = self._peer_state.get(addr, (1, 0))
            out_ssrc = SERVER_RTP_SSRC if parsed.ssrc != SERVER_RTP_SSRC else (SERVER_RTP_SSRC ^ 1)
            outbound = build_rtp_packet(
                payload_type=parsed.payload_type,
                sequence_number=seq,
                timestamp=ts,
                ssrc=out_ssrc,
                payload=parsed.payload,
            )
            self.transport.sendto(outbound, addr)
            ts_step = 160 if parsed.payload_type in (0, 8) else 320
            self._peer_state[addr] = ((seq + 1) & 0xFFFF, (ts + ts_step) & 0xFFFFFFFF)
            self.server.packets_sent += 1

        if self.server.packets_received % 100 == 1:
            logger.info(
                "RTP Echo stats | rx=%d tx=%d bytes=%d pt=%d peer=%s",
                self.server.packets_received,
                self.server.packets_sent,
                self.server.bytes_received,
                parsed.payload_type,
                self.server.last_peer,
            )


class RtpEchoBridgeServer:
    """Local UDP RTP server for Asterisk externalMedia (slin16) echo verification."""

    def __init__(self, listen_host: str = "0.0.0.0", listen_port: int = 40000) -> None:
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.echo_enabled = True
        self.packets_received = 0
        self.packets_sent = 0
        self.bytes_received = 0
        self.last_peer: Optional[str] = None
        self.last_payload_type: Optional[int] = None
        self._transport: Optional[asyncio.DatagramTransport] = None

    async def start(self) -> None:
        if self._transport is not None:
            return
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _RtpEchoProtocol(self),
            local_addr=(self.listen_host, self.listen_port),
        )
        self._transport = transport

    def stop(self) -> None:
        if self._transport is not None:
            self._transport.close()
            self._transport = None

    def stats(self) -> dict:
        return {
            "listening": self._transport is not None,
            "listen_host": self.listen_host,
            "listen_port": self.listen_port,
            "echo_enabled": self.echo_enabled,
            "packets_received": self.packets_received,
            "packets_sent": self.packets_sent,
            "bytes_received": self.bytes_received,
            "last_peer": self.last_peer,
            "last_payload_type": self.last_payload_type,
        }


rtp_echo_server = RtpEchoBridgeServer()
