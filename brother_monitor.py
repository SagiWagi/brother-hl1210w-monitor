#!/usr/bin/env python3
"""
Brother HL-1210W Monitor (sieć / Wi-Fi)

Czyta rzeczywisty stan drukarki z jej panelu WWW (domyślnie http://192.168.1.51),
pokazuje % tonera i bębna, historię błędów i podpowiada, co zrobić po wymianie
tonera na zamiennik. Adres IP zapisuje w brother_config.json.
"""

import json
import threading
import tkinter as tk
from datetime import datetime
from tkinter import ttk, messagebox

from brother_ews import (BrotherEWS, RESET_INSTRUKCJA, OK_STATES, alerts_to_send, diagnose,
                         load_config, notify, save_config)

REFRESH_SECONDS = 30


class MonitorGUI:
    title = "Brother HL-1210W Monitor (sieć)"

    def __init__(self):
        self.cfg = load_config()
        self.root = tk.Tk()
        self.root.title(self.title)
        self.root.geometry("680x600")
        self.ews = None
        self.monitoring = False
        self.create_widgets()
        self.extra_widgets()
        self.root.after(200, self.connect)

    # --- UI ---------------------------------------------------------------
    def create_widgets(self):
        top = ttk.Frame(self.root)
        top.pack(fill=tk.X, padx=10, pady=5)
        ttk.Label(top, text="IP drukarki:").pack(side=tk.LEFT)
        self.ip_var = tk.StringVar(value=self.cfg.get("printer_ip"))
        ttk.Entry(top, textvariable=self.ip_var, width=16).pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="Połącz", command=self.connect).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="Odśwież", command=self.refresh).pack(side=tk.LEFT, padx=3)
        ttk.Button(top, text="Otwórz panel WWW", command=self.open_web).pack(side=tk.LEFT, padx=3)
        self.notify_var = tk.BooleanVar(value=self.cfg.get("notifications", True))
        ttk.Checkbutton(top, text="Powiadomienia", variable=self.notify_var,
                        command=self.toggle_notify).pack(side=tk.LEFT, padx=6)

        sf = ttk.LabelFrame(self.root, text="Stan drukarki")
        sf.pack(fill=tk.X, padx=10, pady=5)
        self.status_lbl = ttk.Label(sf, text="Status: ---", font=("Segoe UI", 11, "bold"))
        self.status_lbl.grid(row=0, column=0, columnspan=3, sticky="w", padx=5, pady=3)

        ttk.Label(sf, text="Toner:").grid(row=1, column=0, sticky="w", padx=5)
        self.toner_bar = ttk.Progressbar(sf, length=250, maximum=100)
        self.toner_bar.grid(row=1, column=1, padx=5, pady=2)
        self.toner_lbl = ttk.Label(sf, text="---")
        self.toner_lbl.grid(row=1, column=2, sticky="w")

        ttk.Label(sf, text="Bęben:").grid(row=2, column=0, sticky="w", padx=5)
        self.drum_bar = ttk.Progressbar(sf, length=250, maximum=100)
        self.drum_bar.grid(row=2, column=1, padx=5, pady=2)
        self.drum_lbl = ttk.Label(sf, text="---")
        self.drum_lbl.grid(row=2, column=2, sticky="w")

        self.misc_lbl = ttk.Label(sf, text="")
        self.misc_lbl.grid(row=3, column=0, columnspan=3, sticky="w", padx=5, pady=3)

        af = ttk.Frame(self.root)
        af.pack(fill=tk.X, padx=10, pady=5)
        ttk.Button(af, text="Instrukcja po wymianie tonera",
                   command=self.show_reset_help).pack(side=tk.LEFT, padx=3)
        ttk.Button(af, text="Replace Toner: Continue",
                   command=lambda: self.set_mode("Continue")).pack(side=tk.LEFT, padx=3)
        ttk.Button(af, text="Replace Toner: Stop",
                   command=lambda: self.set_mode("Stop")).pack(side=tk.LEFT, padx=3)
        ttk.Button(af, text="Wyczyść log", command=self.clear_log).pack(side=tk.LEFT, padx=3)

        lf = ttk.LabelFrame(self.root, text="Log / diagnoza")
        lf.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.log = tk.Text(lf, height=14, wrap="word")
        sb = ttk.Scrollbar(lf, command=self.log.yview)
        self.log.configure(yscrollcommand=sb.set)
        self.log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)

    def extra_widgets(self):
        """Miejsce na dodatki w wersji USB."""

    # --- logika -------------------------------------------------------------
    def connect(self):
        ip = self.ip_var.get().strip()
        if not ip:
            messagebox.showerror("Błąd", "Wprowadź adres IP drukarki")
            return
        self.ews = BrotherEWS(ip)
        if self.cfg.get("printer_ip") != ip:
            self.cfg["printer_ip"] = ip
            save_config(self.cfg)
        self.log_message(f"Łączenie z http://{ip} ...")
        self.last_tips = None
        self.refresh()
        if not self.monitoring:
            self.monitoring = True
            self.root.after(REFRESH_SECONDS * 1000, self.periodic)

    def periodic(self):
        self.refresh(quiet=True)
        self.root.after(REFRESH_SECONDS * 1000, self.periodic)

    def refresh(self, quiet=False):
        if not self.ews:
            return
        def work():
            try:
                s = self.ews.get_summary()
                self.root.after(0, lambda: self.show(s, quiet))
            except Exception as e:
                self.root.after(0, lambda: self.log_message(f"Brak połączenia z drukarką: {e}"))
        threading.Thread(target=work, daemon=True).start()
        self.refresh_extra()

    def refresh_extra(self):
        """Dodatkowe odświeżanie w wersji USB."""

    def show(self, s, quiet=False):
        st = s["device_status"]
        ok = st.lower() in OK_STATES
        self.status_lbl.config(text=f"Status: {st}", foreground="green" if ok else "red")
        t, d = s["toner_percent"], s["drum_percent"]
        self.toner_bar["value"] = t or 0
        self.toner_lbl.config(text="---" if t is None else f"{t:.0f}%")
        self.drum_bar["value"] = d or 0
        self.drum_lbl.config(text="---" if d is None else f"{d:.0f}% (~{s['drum_pages']} str.)")
        self.misc_lbl.config(text=(f"Licznik stron: {s['page_counter']}   "
                                   f"Wymian tonera: {s['toner_replace_count']}   "
                                   f"Replace Toner: {s['replace_toner_mode']}   "
                                   f"FW: {s['firmware']}"))
        tips = diagnose(s)
        if not quiet or tips != self.last_tips:
            self.log_message(f"Status: {st}, toner {t}%, bęben {d}%")
            last = ", ".join(f"{e} (str. {p})" for e, p in s["errors"][:3])
            if last:
                self.log_message(f"Ostatnie błędy: {last}")
            for tip in tips:
                self.log_message("→ " + tip)
        self.last_tips = tips
        self.send_alerts(s)

    def send_alerts(self, s):
        before = json.dumps(self.cfg.get("notified", {}), sort_keys=True)
        alerts = alerts_to_send(s, self.cfg)
        if json.dumps(self.cfg.get("notified", {}), sort_keys=True) != before:
            save_config(self.cfg)
        for title, msg in alerts:
            self.log_message(f"Powiadomienie: {title} - {msg}")
            if self.notify_var.get():
                notify(title, msg)

    def toggle_notify(self):
        self.cfg["notifications"] = self.notify_var.get()
        save_config(self.cfg)

    def set_mode(self, mode):
        if not self.ews:
            return
        try:
            now = self.ews.set_replace_toner_mode(mode)
            self.log_message(f"Ustawiono Replace Toner = {now}")
            self.refresh()
        except Exception as e:
            messagebox.showerror("Błąd", f"Nie udało się zmienić ustawienia: {e}")

    def show_reset_help(self):
        messagebox.showinfo("Po wymianie tonera", RESET_INSTRUKCJA)

    def open_web(self):
        import webbrowser
        webbrowser.open(f"http://{self.ip_var.get().strip()}/general/information.html?kind=item")

    def clear_log(self):
        self.log.delete("1.0", tk.END)

    def log_message(self, msg):
        self.log.insert(tk.END, f"[{datetime.now():%H:%M:%S}] {msg}\n")
        self.log.see(tk.END)

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    MonitorGUI().run()
