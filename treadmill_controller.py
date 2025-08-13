import asyncio
from bleak import BleakClient

TREADMILL_ADDR = "Your-Treadmill-Address"
CTRL_UUID = "00002ad9-0000-1000-8000-00805f9b34fb"

class TreadmillController:
    def __init__(self, addr=TREADMILL_ADDR):
        self.addr = addr
        self.client = BleakClient(self.addr)

    async def connect(self):
        await self.client.connect()

    async def disconnect(self):
        await self.client.stop_notify(CTRL_UUID)
        await self.client.disconnect()

    async def start(self):
        await self._send_command(bytearray([0x07]), "Start/Resume")
        # Treadmill ignores new commands until after 3 second countdown
        await asyncio.sleep(3)

    async def pause(self):
        await self._send_command(bytearray([0x08, 0x02]), "Pause")

    async def stop(self):
        await self._send_command(bytearray([0x08, 0x01]), "Stop")

    async def set_speed_kmh(self, kmh):
        if kmh < 1.0:
            kmh = 1.0
        if kmh > 6.0:
            kmh = 6.0
        val = int(kmh * 100)
        cmd = bytearray([0x02, val & 0xFF, (val >> 8) & 0xFF])
        await self._send_command(cmd, f"Set Speed {kmh:.2f} km/h")

    async def _send_command(self, cmd, label=""):
        await self.client.write_gatt_char(CTRL_UUID, cmd, response=True)
        await asyncio.sleep(1)