import asyncio
import threading
import time
import tkinter as tk
import json
from datetime import date
from pathlib import Path

from treadmill_controller import TreadmillController


CONFIG_FILE = Path("treadmill_stats.json")


class TreadmillGUI:
    def __init__(self, master):
        self.master = master
        self.master.title("Treadmill Controller")
        self.speed = 1.0  # km/h
        self.last_speed = self.speed
        self.is_running = False

        # Timer tracking
        self.start_time = None
        self.elapsed_time = 0  # seconds (this session)
        self.distance_km = 0   # this session

        # Daily totals
        self.daily_time = 0  # seconds
        self.daily_distance = 0
        self.load_daily_stats()

        self.update_timer_job = None

        # Status label
        self.status_label = tk.Label(master, text="Connecting...", font=(None, 16))
        self.status_label.pack(pady=10)

        # Timer label
        self.timer_label = tk.Label(master, text=self.format_timer_label(), font=(None, 14))
        self.timer_label.pack(pady=5)

        # Daily stats label
        self.daily_label = tk.Label(master, text=self.format_daily_label(), font=(None, 12))
        self.daily_label.pack(pady=5)

        # Buttons frame
        btn_frame = tk.Frame(master)
        btn_frame.pack(padx=10, pady=10)

        btn_font = (None, 40)
        btn_opts = {"font": btn_font, "width": 3, "height": 1}

        # Up
        self.btn_up = tk.Button(btn_frame, text="🔼", command=self.on_up, **btn_opts)
        self.btn_up.grid(row=0, column=0, padx=10)

        # Pause/Resume
        self.btn_toggle = tk.Button(btn_frame, text="▶️", command=self.on_toggle, **btn_opts)
        self.btn_toggle.grid(row=0, column=1, padx=10)

        # Stop
        self.btn_stop = tk.Button(btn_frame, text="⏹️", command=self.on_stop, **btn_opts)
        self.btn_stop.grid(row=0, column=2, padx=10)

        # Down
        self.btn_down = tk.Button(btn_frame, text="🔽", command=self.on_down, **btn_opts)
        self.btn_down.grid(row=0, column=3, padx=10)

        # Disable until connected
        self.set_buttons_state("disabled")

        # Async event loop in background thread
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.start_loop, daemon=True).start()

        # Controller
        self.controller = TreadmillController()
        self.schedule(self.connect_controller(), "Connecting...")

        # Close handling
        self.master.protocol("WM_DELETE_WINDOW", self.on_close)

        # Keyboard shortcuts
        master.bind("<Up>", lambda e: self.on_up())
        master.bind("<Down>", lambda e: self.on_down())
        master.bind("<space>", lambda e: self.on_toggle())
        master.bind("<Return>", lambda e: self.on_stop())

    # -------------------------
    # Config handling
    # -------------------------
    def load_daily_stats(self):
        today_str = date.today().isoformat()
        if CONFIG_FILE.exists():
            try:
                with open(CONFIG_FILE, "r") as f:
                    data = json.load(f)
                if data.get("date") == today_str:
                    self.daily_time = data.get("time_sec", 0)
                    self.daily_distance = data.get("distance_km", 0)
                else:
                    self.daily_time = 0
                    self.daily_distance = 0
            except Exception:
                self.daily_time = 0
                self.daily_distance = 0
        else:
            self.daily_time = 0
            self.daily_distance = 0

    def save_daily_stats(self):
        today_str = date.today().isoformat()
        data = {
            "date": today_str,
            "time_sec": self.daily_time,
            "distance_km": self.daily_distance
        }
        try:
            with open(CONFIG_FILE, "w") as f:
                json.dump(data, f)
        except Exception as e:
            print(f"Failed to save stats: {e}")

    # -------------------------
    # Thread-safe UI helpers
    # -------------------------
    def set_status(self, text):
        self.master.after(0, lambda: self.status_label.config(text=text))

    def set_buttons_state(self, state):
        self.master.after(0, lambda: [
            self.btn_up.config(state=state),
            self.btn_down.config(state=state),
            self.btn_toggle.config(state=state),
            self.btn_stop.config(state=state)
        ])

    # -------------------------
    # Async helpers
    # -------------------------
    def start_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_forever()

    def schedule(self, coro, status_text=None):
        if status_text:
            self.set_status(status_text)
        asyncio.run_coroutine_threadsafe(self._wrap(coro), self.loop)

    async def _wrap(self, coro):
        try:
            await coro
        except Exception as e:
            self.set_status(f"Error: {e}")

    async def connect_controller(self):
        self.set_buttons_state("disabled")
        try:
            await self.controller.connect()
            self.set_status("Ready")
            self.set_buttons_state("normal")
        except Exception as e:
            self.set_status(f"Connection failed: {e}")

    # -------------------------
    # Timer methods
    # -------------------------
    def start_timer(self):
        if not self.start_time:
            self.start_time = time.time()
            self.update_timer()

    def stop_timer(self):
        if self.start_time:
            elapsed_now = time.time() - self.start_time
            self.elapsed_time += elapsed_now
            self.daily_time += elapsed_now
            self.start_time = None
        if self.update_timer_job:
            self.master.after_cancel(self.update_timer_job)
            self.update_timer_job = None
        self.save_daily_stats()

    def reset_timer(self):
        self.start_time = None
        self.elapsed_time = 0
        self.distance_km = 0
        self.update_timer_label(0, 0)

    def update_timer(self):
        total_elapsed = self.elapsed_time
        if self.start_time:
            delta_sec = time.time() - self.start_time
            total_elapsed += delta_sec
            # Update distance
            dist_now = (self.speed / 3600)
            self.distance_km += dist_now
            self.daily_distance += dist_now
        self.update_timer_label(total_elapsed, self.distance_km)
        self.daily_label.config(text=self.format_daily_label())
        self.update_timer_job = self.master.after(1000, self.update_timer)

    def update_timer_label(self, elapsed, distance):
        self.timer_label.config(text=self.format_timer_label(elapsed, distance))

    def format_timer_label(self, elapsed=None, distance=None):
        if elapsed is None:
            elapsed = self.elapsed_time
        if distance is None:
            distance = self.distance_km
        h, rem = divmod(int(elapsed), 3600)
        m, s = divmod(rem, 60)
        return f"Time: {h:02}:{m:02}:{s:02} | Dist: {distance:.2f} km"

    def format_daily_label(self):
        h, rem = divmod(int(self.daily_time), 3600)
        m, s = divmod(rem, 60)
        return f"Today's Total: {h:02}:{m:02}:{s:02} | {self.daily_distance:.2f} km"

    # -------------------------
    # Button actions
    # -------------------------
    def on_up(self):
        self.speed = min(self.speed + 0.1, 6.0)
        self.last_speed = self.speed
        text = f"Speed: {self.speed:.1f} km/h"
        self.schedule(self.controller.set_speed_kmh(self.speed), text)

    def on_down(self):
        self.speed = max(self.speed - 0.1, 1.0)
        self.last_speed = self.speed
        text = f"Speed: {self.speed:.1f} km/h"
        self.schedule(self.controller.set_speed_kmh(self.speed), text)

    def on_toggle(self):
        if not self.is_running:
            self.schedule(self.resume_sequence())
        else:
            self.schedule(self.controller.pause(), "Paused")
            self.btn_toggle.config(text="▶️")
            self.is_running = False
            self.stop_timer()

    async def resume_sequence(self):
        self.set_status("Starting...")
        self.btn_toggle.config(text="⏸️")
        self.is_running = True
        self.start_timer()
        await self.controller.start()
        await asyncio.sleep(3)  # treadmill's countdown
        await self.controller.set_speed_kmh(self.last_speed)
        self.set_status(f"Running at {self.last_speed:.1f} km/h")

    def on_stop(self):
        self.schedule(self.controller.stop(), "Stopped")
        self.is_running = False
        self.btn_toggle.config(text="▶️")
        self.set_status("Stopped - Speed reset to 1.0 km/h")
        self.speed = 1.0
        self.last_speed = 1.0
        self.stop_timer()
        self.reset_timer()

    def on_close(self):
        self.stop_timer()
        self.save_daily_stats()
        self.schedule(self.controller.disconnect(), "Disconnecting...")
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.master.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = TreadmillGUI(root)
    root.mainloop()
