"""Optional MQTT delivery through an externally configured, connected client."""

import json


class MqttPublisher:
    def __init__(self, client, topic: str = "hardwarelab/events/dispensed"):
        self.client = client
        self.topic = topic

    def __call__(self, event: dict) -> None:
        receipt = self.client.publish(self.topic, json.dumps(event), qos=1, retain=False)
        if receipt.rc != 0:
            raise ConnectionError("MQTT publish rejected")
        receipt.wait_for_publish(timeout=5)
        if not receipt.is_published():
            raise TimeoutError("MQTT acknowledgement pending")
