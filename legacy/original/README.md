# Archived dispenser source

Start with [main.py](dispenser/main.py). Its imports assume a package
context from the repository root. Do not run the scripts on a connected
device. Several modules configure hardware during import.

The original `Code/README.txt` distinguished the individual sensor examples
from the complete application. The following map tracks their new locations.

| Original file or group | Current location |
| --- | --- |
| `Myfolder/mfrc522/final_main.py` | [Dispenser loop](dispenser/main.py) |
| `final_main2.py` | [Motor subscriber](dispenser/mqtt_motor_subscriber.py) |
| `Individual sensor actuator/mqttpublish.py` | [Command publisher](dispenser/mqtt_publisher.py) |
| `Checkvalidity.py` | [Card lookup](dispenser/card_validation.py) |
| `handler.py` | [Operator stock entry](dispenser/stock_entry.py) |
| `keypad.py`, `buzzer.py` | [Dispenser peripherals](dispenser/) |
| `Individual sensor actuator/read.py` | [Reader demonstration](prototypes/card_reader_demo.py) |
| `MFRC522.py` | [Low-level RFID driver](vendor/mfrc522/rfid_driver.py) |
| `SimpleMFRC522.py`, `Write.py` | [Reader wrapper](vendor/mfrc522/rfid_reader.py) and [card writer](vendor/mfrc522/write_card.py) |
| `Myfolder/LICENSE` | [Original license text](dispenser/LICENSE) |

Identical copies shared by the two application directories and the vendor
package were consolidated before editing. The vendor package retains its
MFRC522 chip name and public class names. Its short `__init__.py` exports
those classes. See the [baseline audit](../../docs/original-implementation.md)
for the original revision and known limitations.
