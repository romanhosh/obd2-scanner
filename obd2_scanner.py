"""
obd2_scanner.py
---------------
Me and my dad use an OBD2 scanner on the E46 already but the apps
we use are basic. Wanted to build my own version in Python with more
detailed code reading and eventually turn it into a full app.

Usage:
    scanner = OBD2Scanner("COM3")         # Windows
    scanner = OBD2Scanner("/dev/rfcomm0") # Mac/Linux
    scanner.connect()
    scanner.show_live_data()
    scanner.show_trouble_codes()
    scanner.disconnect()
"""

import serial
import time


BAUDRATE = 38400
TIMEOUT  = 2

# first hex digit of a raw DTC tells you if its engine, chassis, body, or network
DTC_PREFIX = {
    "0": "P0", "1": "P1", "2": "P2", "3": "P3",
    "4": "C0", "5": "C1", "6": "C2", "7": "C3",
    "8": "B0", "9": "B1", "A": "B2", "B": "B3",
    "C": "U0", "D": "U1", "E": "U2", "F": "U3",
}


class OBD2Scanner:

    def __init__(self, port):
        self.port = port
        self.conn = None

        # using a Bluetooth ELM327 adapter i got for christmas


    def connect(self):
        """Connect to the adapter and run setup."""
        try:
            self.conn = serial.Serial(
                port=self.port,
                baudrate=BAUDRATE,
                timeout=TIMEOUT
            )
            print(f"Connected to {self.port}")
            self._setup_adapter()
            return True

        except serial.SerialException as e:
            print(f"Connection failed: {e}")
            return False


    def _setup_adapter(self):
        # AT commands to get the ELM327 ready before talking to the car
        commands = [
            ("ATZ",   "Resetting"),
            ("ATE0",  "Echo off"),
            ("ATL0",  "Line feeds off"),
            ("ATH1",  "Headers on"),
            ("ATSP0", "Auto protocol"),
        ]

        for cmd, msg in commands:
            print(f"  {msg}...")
            self._send(cmd)
            time.sleep(0.5)

        print("Ready.\n")


    def _send(self, command):
        # send command, read until '>' which means adapter is done
        self.conn.reset_input_buffer()
        self.conn.write((command + "\r").encode())
        raw = self.conn.read_until(b">")
        return raw.decode(errors="ignore").strip()


    def _parse(self, raw):
        # strip out junk lines so we only work with actual data
        bad    = ["NO DATA", "ERROR", "SEARCHING", "?"]
        echoes = ["ATZ", "ATE0", "ATL0", "ATH1", "ATSP0", "010C", "010D", "03", "04"]
        lines  = []

        for line in raw.splitlines():
            line = line.strip().upper()
            if not line:
                continue
            if any(w in line for w in bad):
                continue
            if line in echoes:
                continue
            lines.append(line)

        return lines


    def get_rpm(self):
        # started with RPM and speed since they're the most basic engine stats
        # PID 010C = engine RPM
        # formula from the OBD2 spec: ((A * 256) + B) / 4
        lines = self._parse(self._send("010C"))

        for line in lines:
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "41" and parts[1] == "0C":
                try:
                    A = int(parts[2], 16)
                    B = int(parts[3], 16)
                    return ((A * 256) + B) // 4
                except ValueError:
                    pass

        return None


    def get_speed(self):
        # PID 010D = speed in km/h, convert to mph
        lines = self._parse(self._send("010D"))

        for line in lines:
            parts = line.split()
            if len(parts) >= 3 and parts[0] == "41" and parts[1] == "0D":
                try:
                    kmh = int(parts[2], 16)
                    return round(kmh * 0.621371)
                except ValueError:
                    pass

        return None


    def show_live_data(self, seconds=10):
        """Print RPM and speed every second."""
        print(f"-- Live Data ({seconds}s) --")

        for _ in range(seconds):
            rpm   = self.get_rpm()
            speed = self.get_speed()

            rpm_text   = f"{rpm} RPM"   if rpm   is not None else "No data"
            speed_text = f"{speed} MPH" if speed is not None else "No data"

            print(f"  RPM: {rpm_text:<15}  Speed: {speed_text}")
            time.sleep(1)

        print()


    def _decode_dtc(self, high, low):
        # turn two hex bytes into a readable code like P0420
        # look up the code with your car model to find the actual problem
        # ex: "1999 BMW E46 P0420" gets way better results than just the code alone
        prefix = DTC_PREFIX.get(high[0], "P0")
        number = high[1] + low
        return prefix + number


    def get_trouble_codes(self):
        """Pull stored DTCs from the car. Returns list like ['P0420', 'P0171']."""
        lines = self._parse(self._send("03"))
        codes = []

        for line in lines:
            parts = line.split()

            if not parts or parts[0] != "43":
                continue

            data = parts[1:]  # skip the 43 header
            for i in range(0, len(data) - 1, 2):
                high = data[i]
                low  = data[i + 1]

                if high == "00" and low == "00":
                    continue  # empty slot

                codes.append(self._decode_dtc(high, low))

        return codes


    def show_trouble_codes(self):
        print("-- Trouble Codes --")
        codes = self.get_trouble_codes()

        if not codes:
            print("  All clear.\n")
        else:
            print(f"  {len(codes)} code(s) found:")
            for code in codes:
                print(f"  -> {code}")
            print("  obd-codes.com to look them up\n")


    def clear_trouble_codes(self):
        # probably the most used function honestly
        # clear codes all the time on the E46 and Highlander
        # BMW goes into limp mode, clearing it brings it back to normal
        # Highlander just gets a check engine light for the clogged cats
        print("-- Clear Codes --")
        answer = input("Sure? This resets everything. (yes/no): ").strip().lower()

        if answer != "yes":
            print("Cancelled.\n")
            return

        raw = self._send("04")

        if "44" in raw.upper():
            print("Cleared.\n")
        else:
            print("Something went wrong:", raw)


    def disconnect(self):
        if self.conn and self.conn.is_open:
            self.conn.close()
            print("Disconnected.")


if __name__ == "__main__":
    scanner = OBD2Scanner("COM3")  # change to your port

    if scanner.connect():
        scanner.show_live_data(seconds=5)
        scanner.show_trouble_codes()

        # scanner.clear_trouble_codes()

        scanner.disconnect()
