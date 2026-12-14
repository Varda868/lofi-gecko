"""python -m lofi_stems start|passwort [einstellungen.json]"""
import getpass
import logging
import sys

from .einstellungen import laden, passwort_eintragen

VORGABE = "/etc/lofi-stems/einstellungen.json"


def main(argv):
    befehl, datei = (argv + [""])[0], (argv[1] if len(argv) > 1 else VORGABE)
    if befehl == "start":
        import uvicorn

        from .dienst import app_bauen
        logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
        e = laden(datei)
        uvicorn.run(app_bauen(datei), host=e.adresse, port=e.port, log_level="warning", server_header=False)
        return 0
    if befehl == "passwort":
        eins = getpass.getpass("Neues Passwort für die App (mindestens 8 Zeichen): ")
        if len(eins) < 8 or not eins.isprintable():
            print("Zu kurz oder mit Steuerzeichen, nichts geändert.")
            return 1
        if eins != getpass.getpass("Noch einmal: "):
            print("Die beiden Eingaben sind verschieden, nichts geändert.")
            return 1
        passwort_eintragen(datei, eins)
        print("Gespeichert (nur als Hash). Jetzt den Dienst neu starten: sudo systemctl restart lofi-stems")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
