#!/usr/bin/env python3
"""
Wspólny moduł dla Brother HL-1210W: odczyt i ustawienia przez wbudowany
panel WWW drukarki (EWS), np. http://192.168.1.51

Drukarka NIE pozwala zdalnie "zresetować" licznika tonera ani wyłączyć
jego kontroli. Realnie można:
  * odczytać status, % tonera, licznik stron, historię błędów,
  * przełączyć opcję "Replace Toner" (Stop / Continue),
  * po wymianie tonera wykonać reset licznika przyciskiem Go na drukarce
    (instrukcja: RESET_INSTRUKCJA).
"""

import html
import json
import os
import re
import urllib.parse
import urllib.request

DEFAULT_IP = "192.168.1.51"
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brother_config.json")

RESET_INSTRUKCJA = """\
WŁAŚCIWY TONER: TN-1050 (lub zamiennik z HL-1210W na liście zgodności).
NIE pasuje TN-1090 (do HL-1222WE / DCP-1622WE) - drukarka zgłasza wtedy
"No Toner", bo nie wykrywa wkładu (sprawdzone 2026-12-22).

Reset licznika tonera Brother HL-1210W (po włożeniu nowego zamiennika):

Przycisk Go = przycisk z ikoną włącznika (NIE przycisk Wi-Fi).
Uwaga: przytrzymanie włącznika przy włączonej drukarce ją WYŁĄCZA,
dlatego reset zaczyna się od drukarki wyłączonej.

1. Drukarka WYŁĄCZONA, toner z bębnem włożony.
2. Otwórz przednią pokrywę.
3. Naciśnij i TRZYMAJ włącznik - drukarka się włączy; trzymaj dalej,
   aż zapalą się wszystkie diody (Toner, Drum, Error, Ready), puść.
   Diody zgasną.
4. Naciśnij włącznik 2 razy (krótko, ok. 1 s odstępu) i poczekaj,
   aż zapalą się wszystkie diody.
5. Naciśnij włącznik 5 razy (krótko, ok. 1 s odstępu).
6. Gdy dioda Toner zgaśnie, zamknij pokrywę.
7. W programie kliknij "Odśwież": Toner powinien wrócić do 100%,
   a licznik wymian tonera wzrosnąć o 1.

Jeśli nie zadziała: powtórz od kroku 1, z pokrywą otwartą przez cały czas.

Uwaga: nowe zamienniki TN-1050/TN-1030 mają zwykle zębatkę resetującą
z boku wkładu. Jeśli jej brak albo jest już obrócona, drukarka nie zauważy
nowego tonera i trzeba ręcznie zrobić reset jak wyżej.
"""


TONER_LOW_PERCENT = 10
DRUM_LOW_PERCENT = 5


def notify(title, message):
    """Powiadomienie Windows (toast). Bez dodatkowych bibliotek - przez PowerShell."""
    import subprocess
    esc = lambda s: (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                     .replace("'", "''"))
    ps = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] | Out-Null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] | Out-Null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
        f"$x.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{esc(title)}</text>"
        f"<text>{esc(message)}</text></binding></visual></toast>');"
        "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
        "[Windows.UI.Notifications.ToastNotification]::new($x))"
    )
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError:
        pass


OK_STATES = ("ready", "sleep", "deep sleep", "printing", "warming up", "cooling down")


def alerts_to_send(s, cfg):
    """
    Zwraca listę (tytuł, treść) powiadomień do wysłania i aktualizuje w cfg
    zapamiętany stan, żeby to samo powiadomienie nie wracało przy każdym
    odświeżeniu ani po ponownym uruchomieniu programu.
    """
    sent = cfg.setdefault("notified", {})
    out = []

    st = s["device_status"]
    if st.lower() not in OK_STATES:
        if sent.get("status") != st:
            tips = diagnose(s)
            out.append((f"Drukarka: {st}", tips[0] if tips else "Sprawdź drukarkę."))
        sent["status"] = st
    else:
        sent["status"] = None

    t = s["toner_percent"]
    if t is not None:
        if 0 < t <= TONER_LOW_PERCENT and not sent.get("toner_low"):
            out.append(("Mało tonera", f"Zostało ok. {t:.0f}%. Kup zamiennik TN-1050 (HL-1210W)."))
            sent["toner_low"] = True
        elif t > TONER_LOW_PERCENT:
            sent["toner_low"] = False

    d = s["drum_percent"]
    if d is not None:
        if d <= DRUM_LOW_PERCENT and not sent.get("drum_low"):
            out.append(("Bęben bliski końca",
                        f"Zostało ok. {d:.0f}% (~{s['drum_pages']} stron). Bęben: DR-1090 / DR-1050."))
            sent["drum_low"] = True
        elif d > DRUM_LOW_PERCENT:
            sent["drum_low"] = False
    return out


def load_config():
    cfg = {"printer_ip": DEFAULT_IP}
    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def _text(fragment):
    return html.unescape(re.sub(r"<[^>]+>", " ", fragment)).replace("\xa0", " ").split()


def _clean(fragment):
    return " ".join(_text(fragment))


class BrotherEWS:
    def __init__(self, ip=DEFAULT_IP, timeout=8):
        ip = ip.strip()
        if not ip.startswith("http"):
            ip = "http://" + ip
        self.base = ip.rstrip("/")
        self.timeout = timeout

    # --- HTTP -----------------------------------------------------------
    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
            return r.read().decode("iso-8859-1", errors="replace")

    def _post(self, path, data):
        body = urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(self.base + path, data=body)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return r.read().decode("iso-8859-1", errors="replace")

    # --- odczyt -----------------------------------------------------------
    def get_device_status(self):
        page = self._get("/general/status.html")
        m = re.search(r'class="moni[^"]*">(.*?)</span>', page, re.S)
        return _clean(m.group(1)) if m else "Nieznany"

    def get_maintenance(self):
        """Słownik z danymi ze strony Maintenance Information."""
        page = self._get("/general/information.html?kind=item")
        info = {}
        for group in re.findall(r'<div class="contentsGroup">(.*?)</div>', page, re.S):
            h = re.search(r"<h3>(.*?)</h3>", group, re.S)
            section = _clean(h.group(1)) if h else ""
            for dt, dd in re.findall(r"<dt>(.*?)</dt><dd>(.*?)</dd>", group, re.S):
                info[f"{section} / {_clean(dt)}" if section else _clean(dt)] = _clean(dd)
        info["errors"] = [
            (_clean(e), _clean(p).replace("Page :", "").strip())
            for e, p in re.findall(r"<tr><th>\d+</th><td>(.*?)</td><td>(.*?)</td></tr>", page, re.S)
        ]
        return info

    @staticmethod
    def _percent(value):
        m = re.search(r"([\d.]+)\s*%", value or "")
        return float(m.group(1)) if m else None

    @staticmethod
    def _int(value):
        m = re.search(r"\d+", value or "")
        return int(m.group(0)) if m else None

    def get_replace_toner_mode(self):
        page = self._get("/general/replacetoner.html")
        m = re.search(r'name="B216" value="(\d)"\s+checked', page)
        return {"1": "Continue", "2": "Stop"}.get(m.group(1) if m else "", "Nieznany")

    def get_summary(self):
        mi = self.get_maintenance()
        return {
            "device_status": self.get_device_status(),
            "toner_percent": self._percent(mi.get("Remaining Life / Toner**")),
            "drum_percent": self._percent(mi.get("Remaining Life / (% of Life Remaining)")),
            "drum_pages": self._int(mi.get("Remaining Life / Drum Unit*")),
            "page_counter": self._int(mi.get("Device Status / Page Counter")),
            "toner_replace_count": self._int(mi.get("Replace Count / Toner")),
            "firmware": mi.get("Node Information / Main Firmware Version"),
            "errors": mi.get("errors", []),
            "replace_toner_mode": self.get_replace_toner_mode(),
        }

    # --- ustawienia ----------------------------------------------------------
    def set_replace_toner_mode(self, mode):
        """mode: 'Continue' albo 'Stop'. Zwraca tryb odczytany po zapisie."""
        value = {"continue": "1", "stop": "2"}[mode.lower()]
        self._post("/general/replacetoner.html",
                   {"pageid": "13", "postif_registration_reject": "1", "B216": value})
        return self.get_replace_toner_mode()


def diagnose(s):
    """Zwraca listę komunikatów-wskazówek na podstawie get_summary()."""
    tips = []
    st = s["device_status"].lower()
    if "no toner" in st:
        tips.append("'No Toner' = drukarka NIE WYKRYWA wkładu (sprawdzone: ze starym tonerem "
                    "pokazuje 'Replace Toner', z wadliwym zamiennikiem 'No Toner'). "
                    "Wyjmij i włóż toner w bęben do kliknięcia, zdejmij wszystkie "
                    "zabezpieczenia/taśmy, obejrzyj zębatkę resetującą z boku wkładu. "
                    "Jeśli nic nie pomaga - wkład wadliwy/niekompatybilny, reklamacja. "
                    "Ustawienie Continue NIE pomaga przy 'No Toner'.")
    elif "replace toner" in st or "toner end" in st:
        tips.append("'Replace Toner' = toner zużyty wg licznika. Jeśli to stary wkład - włóż "
                    "nowy TN-1050. Jeśli nowy już jest włożony - licznik się nie wyzerował, "
                    "zrób reset przyciskiem (patrz instrukcja).")
        if s["replace_toner_mode"] == "Stop":
            tips.append("Opcja 'Replace Toner' = Stop. Ustawienie Continue pozwala drukować "
                        "dalej przy tym komunikacie.")
    if s["drum_percent"] is not None and s["drum_percent"] <= 10:
        tips.append(f"Bęben bliski końca życia ({s['drum_percent']:.0f}%, "
                    f"~{s['drum_pages']} stron). Wkrótce pojawi się 'Drum !' - przygotuj DR-1090 lub DR-1050.")
    if not tips and st in ("ready", "sleep", "deep sleep"):
        tips.append("Drukarka gotowa.")
    return tips


if __name__ == "__main__":
    import sys
    ews = BrotherEWS(sys.argv[1] if len(sys.argv) > 1 else load_config()["printer_ip"])
    summary = ews.get_summary()
    for k, v in summary.items():
        print(f"{k}: {v}")
    print("\nDiagnoza:")
    for t in diagnose(summary):
        print(" -", t)
