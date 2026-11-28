"""Bluetooth LE driver for the Fichero / AiYin D11s label printer.

Protocol from https://github.com/0xMH/fichero-printer (docs/PROTOCOL.md, MIT).
"""

import asyncio
import logging

from bleak import BleakClient, BleakScanner

log = logging.getLogger("fichero.printer")

NAME_PREFIXES = ("FICHERO", "D11S")
# (write, notify) pairs in order of preference
CHAR_PAIRS = [
    ("00002af1-0000-1000-8000-00805f9b34fb", "00002af0-0000-1000-8000-00805f9b34fb"),
    ("0000ff02-0000-1000-8000-00805f9b34fb", "0000ff01-0000-1000-8000-00805f9b34fb"),
]
BYTES_PER_ROW = 12
MAX_CHUNK = 200

STATUS_COVER_OPEN = 0x02
STATUS_NO_PAPER = 0x04
STATUS_OVERHEATED = 0x10 | 0x40


class PrinterError(Exception):
    pass


def _is_fichero(name: str | None) -> bool:
    return bool(name) and name.upper().startswith(NAME_PREFIXES)


async def find_device(address: str, timeout: float = 15.0):
    if address:
        dev = await BleakScanner.find_device_by_address(address, timeout=timeout)
        what = f"printer {address}"
    else:
        dev = await BleakScanner.find_device_by_filter(
            lambda d, adv: _is_fichero(d.name or adv.local_name), timeout=timeout
        )
        what = "a Fichero printer"
    if dev is None:
        raise PrinterError(f"Could not find {what}. Is it switched on and nearby?")
    log.info("Using %s (%s)", dev.name, dev.address)
    return dev


async def _prefer_le(dev) -> None:
    """Make BlueZ connect over LE.

    The printer advertises without the "BR/EDR not supported" flag, so BlueZ
    treats it as dual-mode and Device1.Connect() picks the classic bearer,
    failing with br-connection-not-supported. Best effort: never fails a print.
    """
    details = dev.details if isinstance(dev.details, dict) else {}
    path = details.get("path")
    if not path:
        return  # not the BlueZ backend
    try:
        from dbus_fast import BusType, Message, MessageType, Variant
        from dbus_fast.aio import MessageBus

        bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        try:
            reply = await bus.call(Message(
                destination="org.bluez", path=path,
                interface="org.freedesktop.DBus.Properties", member="Set",
                signature="ssv", body=["org.bluez.Device1", "PreferredBearer", Variant("s", "le")],
            ))
            if reply.message_type == MessageType.ERROR:
                log.warning("Could not set PreferredBearer=le (%s); connecting anyway", reply.error_name)
            else:
                log.info("PreferredBearer set to le")
        finally:
            bus.disconnect()
    except Exception as e:
        log.warning("Could not set PreferredBearer=le (%s); connecting anyway", e)


class _Link:
    def __init__(self, client: BleakClient):
        self.client = client
        self.buf = bytearray()
        self.event = asyncio.Event()
        self.write_char = None
        self.chunk = MAX_CHUNK

    async def open(self):
        services = self.client.services
        write = notify = None
        for w, n in CHAR_PAIRS:
            write, notify = services.get_characteristic(w), services.get_characteristic(n)
            if write and notify:
                break
        else:  # fall back to any service offering write-without-response + notify
            for svc in services:
                ws = [c for c in svc.characteristics if "write-without-response" in c.properties]
                ns = [c for c in svc.characteristics if "notify" in c.properties]
                if ws and ns:
                    write, notify = ws[0], ns[0]
                    break
        if not (write and notify):
            raise PrinterError("Connected, but this device has no printer characteristics")
        log.info("write=%s notify=%s", write.uuid, notify.uuid)
        self.write_char = write
        self.chunk = max(20, min(MAX_CHUNK, write.max_write_without_response_size))
        await self.client.start_notify(notify, self._on_notify)

    def _on_notify(self, _char, data: bytearray):
        self.buf.extend(data)
        self.event.set()

    async def send(self, data: bytes, wait: bool = False, timeout: float = 2.0) -> bytes | None:
        if wait:
            self.buf.clear()
            self.event.clear()
        await self.client.write_gatt_char(self.write_char, data, response=False)
        if not wait:
            return None
        try:
            await asyncio.wait_for(self.event.wait(), timeout)
        except asyncio.TimeoutError:
            log.warning("No reply to %s", data.hex())
            return None
        await asyncio.sleep(0.05)  # trailing notification fragments
        return bytes(self.buf)

    async def send_chunked(self, data: bytes):
        for i in range(0, len(data), self.chunk):
            await self.client.write_gatt_char(self.write_char, data[i : i + self.chunk], response=False)
            await asyncio.sleep(0.02)


async def print_raster(address: str, raster: bytes, rows: int, density: int = 2) -> None:
    try:
        dev = await find_device(address)
        await _prefer_le(dev)
        async with BleakClient(dev, timeout=20.0) as client:
            link = _Link(client)
            await link.open()

            await link.send(bytes([0x10, 0xFF, 0x10, 0x00, density]), wait=True)
            await asyncio.sleep(0.1)

            status = await link.send(bytes([0x10, 0xFF, 0x40]), wait=True)
            if status:
                s = status[-1]
                if s & STATUS_COVER_OPEN:
                    raise PrinterError("Printer cover is open")
                if s & STATUS_NO_PAPER:
                    raise PrinterError("Printer is out of labels")
                if s & STATUS_OVERHEATED:
                    raise PrinterError("Printer is overheated, wait a moment")

            await link.send(bytes([0x10, 0xFF, 0x84, 0x00]), wait=True)  # paper: gap labels
            await asyncio.sleep(0.05)
            await link.send(b"\x00" * 12)                                # wake up
            await asyncio.sleep(0.05)
            await link.send(bytes([0x10, 0xFF, 0xFE, 0x01]))             # enable
            await asyncio.sleep(0.05)

            header = bytes([0x1D, 0x76, 0x30, 0x00, BYTES_PER_ROW, 0x00, rows & 0xFF, rows >> 8])
            await link.send_chunked(header + raster)
            await asyncio.sleep(0.5)

            await link.send(bytes([0x1D, 0x0C]))                         # feed to next label
            await asyncio.sleep(0.3)
            done = await link.send(bytes([0x10, 0xFF, 0xFE, 0x45]), wait=True, timeout=60.0)
            if not done or not (done[0] == 0xAA or done.startswith(b"OK")):
                log.warning("Printer did not confirm the end of the job (%r)", done)
    except PrinterError:
        raise
    except Exception as e:  # bleak / dbus errors
        raise PrinterError(f"Bluetooth error: {e}") from e
