"""A mock UDP800: TCP command port plus a Wake-on-LAN listener."""

from __future__ import annotations

import asyncio
import re
import socket
import struct

HOST = "127.0.0.1"
MAC = "aa:bb:cc:dd:ee:ff"


class MockPlayer(asyncio.DatagramProtocol):
    """While off, the player is off the network, as a real UDP800 is."""

    def __init__(self) -> None:
        self.commands: list[str] = []
        self.wake_packets: list[bytes] = []
        self.raw = b""
        self.reply: bytes | None = b"ack\r\n"
        self.reset = False
        self.wakes = True
        self.port = 0
        self.wol_port = 0
        self._server: asyncio.Server | None = None
        self._transport: asyncio.DatagramTransport | None = None
        self._boot: asyncio.Task[None] | None = None

    @property
    def is_on(self) -> bool:
        return self._server is not None

    async def start(self) -> None:
        self._transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(
            lambda: self, local_addr=(HOST, 0)
        )
        self.wol_port = self._transport.get_extra_info("sockname")[1]
        await self.power_on()

    async def power_on(self) -> None:
        if self._server is None:
            self._server = await asyncio.start_server(self._handle, HOST, self.port)
            self.port = self._server.sockets[0].getsockname()[1]

    async def power_off(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None

    async def stop(self) -> None:
        if self._boot:
            await self._boot
        await self.power_off()
        if self._transport:
            self._transport.close()

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            data = await reader.read(64)
            if self.reset:
                sock = writer.get_extra_info("socket")
                sock.setsockopt(
                    socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
                )
                return
            self.raw += data
            if match := re.fullmatch(rb"#([A-Z0-9]{3})\r\n", data):
                self.commands.append(match[1].decode())
                if self.reply:
                    writer.write(self.reply)
                    await writer.drain()
                else:
                    await reader.read()
        finally:
            writer.close()

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.wake_packets.append(data)
        expected = b"\xff" * 6 + bytes.fromhex(MAC.replace(":", "")) * 16
        if data == expected and self.wakes and not self.is_on and not self._boot:
            self._boot = asyncio.create_task(self._async_boot())

    async def _async_boot(self) -> None:
        await asyncio.sleep(0.15)
        await self.power_on()
