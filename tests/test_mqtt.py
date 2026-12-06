import os
import sys
import json
import time
import socket
import pytest
from pathlib import Path
import paho.mqtt.client as mqtt

BASE_DIR = Path(__file__).resolve().parent.parent / "skytracker_onboard"
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


def is_mosquitto_running(host="127.0.0.1", port=1883):
    """Check if Mosquitto broker is listening on localhost."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect((host, port))
        s.close()
        return True
    except (socket.error, ConnectionRefusedError):
        return False


def test_mqtt_payload_structure():
    """Verify RF burst MQTT message serialization structure."""
    payload = {
        "timestamp": "2026-10-03T18:00:00",
        "frequency": 894.2,
        "rssi": -14.5,
        "bandwidth": 200000,
        "source": "rf_sweep_node"
    }
    encoded = json.dumps(payload).encode("utf-8")
    decoded = json.loads(encoded.decode("utf-8"))

    assert decoded["frequency"] == 894.2
    assert decoded["rssi"] == -14.5
    assert "timestamp" in decoded


@pytest.mark.skipif(not is_mosquitto_running(), reason="Mosquitto broker not running on 127.0.0.1:1883")
def test_mqtt_pub_sub_loopback():
    """
    Integration test: Publishes a synthetic burst event to Mosquitto and verifies reception.
    """
    received_messages = []

    def on_connect(client, userdata, flags, reason_code, properties=None):
        client.subscribe("skytracker/test/bursts", qos=1)

    def on_message(client, userdata, msg):
        payload = json.loads(msg.payload.decode("utf-8"))
        received_messages.append(payload)

    # Setup receiver
    sub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test_sub")
    sub_client.on_connect = on_connect
    sub_client.on_message = on_message
    sub_client.connect("127.0.0.1", 1883, keepalive=10)
    sub_client.loop_start()

    time.sleep(0.2)

    # Setup publisher
    pub_client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test_pub")
    pub_client.connect("127.0.0.1", 1883, keepalive=10)

    test_burst = {
        "timestamp": "2026-10-03T18:00:00",
        "frequency": 902.4,
        "rssi": -11.2,
        "source": "synthetic_test"
    }
    pub_client.publish("skytracker/test/bursts", json.dumps(test_burst), qos=1)

    # Wait for message arrival
    for _ in range(20):
        if received_messages:
            break
        time.sleep(0.05)

    sub_client.loop_stop()
    sub_client.disconnect()
    pub_client.disconnect()

    assert len(received_messages) == 1
    assert received_messages[0]["frequency"] == 902.4
    assert received_messages[0]["rssi"] == -11.2
