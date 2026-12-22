#!/usr/bin/env python3
"""
Brother HL-1210W Monitor (USB)

Przez USB Windows udostępnia tylko stan kolejki wydruku (offline, błąd,
zadania). Poziom tonera, bębna i dokładny status ("No Toner" itd.) drukarka
podaje wyłącznie w panelu WWW. Dlatego ten program pokazuje oba źródła:
kolejkę USB z Windows oraz dane z http://<IP> (drukarka jest też w Wi-Fi).
"""

import json
import subprocess
import threading
import tkinter as tk
from tkinter import ttk, messagebox

from brother_monitor import MonitorGUI

PRINTER_NAME_HINT = "HL-1210W"


def windows_printers():
    """Lista drukarek Brother z kolejki Windows wraz ze stanem i liczbą zadań."""
    ps = (
        "Get-Printer | Where-Object { $_.Name -like '*%s*' } | ForEach-Object { "
        "[pscustomobject]@{ Name=$_.Name; Port=$_.PortName; Status=[string]$_.PrinterStatus; "
        "Jobs=@(Get-PrintJob -PrinterName $_.Name -ErrorAction SilentlyContinue).Count } } "
        "| ConvertTo-Json -Compress" % PRINTER_NAME_HINT
    )
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, text=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = r.stdout.strip()
    if not out:
        return []
    data = json.loads(out)
    return data if isinstance(data, list) else [data]


class USBMonitorGUI(MonitorGUI):
    title = "Brother HL-1210W Monitor (USB + panel WWW)"

    def extra_widgets(self):
        f = ttk.LabelFrame(self.root, text="Kolejka Windows")
        f.pack(fill=tk.X, padx=10, pady=5, before=self.root.winfo_children()[2])
        self.queue_lbl = ttk.Label(f, text="---", justify="left")
        self.queue_lbl.pack(side=tk.LEFT, padx=5, pady=3)
        ttk.Button(f, text="Strona testowa (USB)", command=self.test_page).pack(side=tk.RIGHT, padx=5)

    def usb_queue(self):
        return next((p for p in self.queues if p["Port"].upper().startswith("USB")), None)

    def refresh_extra(self):
        def work():
            try:
                q = windows_printers()
                self.root.after(0, lambda: self.show_queues(q))
            except Exception as e:
                self.root.after(0, lambda: self.queue_lbl.config(text=f"Błąd odczytu kolejki: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def show_queues(self, queues):
        self.queues = queues
        if not queues:
            self.queue_lbl.config(text="Brak drukarki Brother w Windows")
            return
        self.queue_lbl.config(text="\n".join(
            f"{p['Name']}  [{p['Port']}]  stan: {p['Status']}  zadań: {p['Jobs']}" for p in queues))

    def test_page(self):
        p = self.usb_queue() if getattr(self, "queues", None) else None
        if not p:
            messagebox.showerror("Błąd", "Nie znaleziono kolejki Brother na porcie USB")
            return
        subprocess.Popen(["rundll32", "printui.dll,PrintUIEntry", "/k", "/n", p["Name"]])
        self.log_message(f"Wysłano stronę testową Windows do: {p['Name']}")


if __name__ == "__main__":
    USBMonitorGUI().run()
