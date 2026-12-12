import math
import sys
from pathlib import Path
import unittest

PC_DIR = Path(__file__).resolve().parents[1] / "pc"
sys.path.insert(0, str(PC_DIR))

from kinematics import forward_kinematics, lerp_angles
from modbus_tcp import compare_value, ModbusError
from network_config import DEFAULT_NETWORK_CONFIG, normalize_network_config, validate_network_config


class KinematicsTests(unittest.TestCase):
    def test_forward_kinematics_returns_all_expected_points(self):
        pose = forward_kinematics([90, 90, 90, 90, 45])
        self.assertEqual(set(pose.keys()), {"base_top", "shoulder", "elbow", "wrist", "tool", "jaw1", "jaw2", "tip", "joints"})
        for name in ("shoulder", "elbow", "wrist", "tool", "jaw1", "jaw2", "tip"):
            self.assertTrue(all(math.isfinite(v) for v in pose[name]))

    def test_horizontal_pose_extends_forward(self):
        pose = forward_kinematics([90, 0, 90, 90, 90])
        # The elbow is at shoulder level when shoulder pitch is zero degrees.
        self.assertAlmostEqual(pose["elbow"][2], pose["shoulder"][2], places=6)

    def test_lerp(self):
        self.assertEqual(lerp_angles([0, 10], [100, 30], 0.5), [50.0, 20.0])


class ModbusConditionTests(unittest.TestCase):
    def test_comparators(self):
        self.assertTrue(compare_value(1, "==", 1))
        self.assertTrue(compare_value(2, ">", 1))
        self.assertTrue(compare_value(2, ">=", 2))
        self.assertTrue(compare_value(0, "!=", 1))
        self.assertFalse(compare_value(1, "<", 1))

    def test_invalid_comparator(self):
        with self.assertRaises(ModbusError):
            compare_value(1, "approximately", 1)


class NetworkConfigTests(unittest.TestCase):
    def test_default_network_config_is_valid(self):
        config = validate_network_config(DEFAULT_NETWORK_CONFIG)
        self.assertEqual(config["wifi"]["ip"], "192.168.4.1")
        self.assertEqual(config["ethernet"]["ip"], "192.168.1.177")

    def test_custom_wifi_and_w5500_values_are_kept(self):
        config = normalize_network_config({
            "wifi": {"ssid": "Robot-Cell", "password": "RobotPass123", "ip": "10.20.0.1",
                     "gateway": "10.20.0.1", "subnet": "255.255.255.0"},
            "ethernet": {"dhcp": False, "ip": "172.16.5.20", "gateway": "172.16.5.1",
                         "subnet": "255.255.255.0", "dns": "1.1.1.1"},
        })
        checked = validate_network_config(config)
        self.assertEqual(checked["wifi"]["ssid"], "Robot-Cell")
        self.assertEqual(checked["ethernet"]["ip"], "172.16.5.20")

    def test_dhcp_does_not_require_static_w5500_values_to_validate(self):
        config = normalize_network_config({"ethernet": {"dhcp": True, "ip": "not-used"}})
        self.assertTrue(validate_network_config(config)["ethernet"]["dhcp"])

    def test_rejects_wifi_ap_masks_outside_esp32_softap_range(self):
        config = normalize_network_config({"wifi": {"subnet": "255.255.0.0"}})
        with self.assertRaises(ValueError):
            validate_network_config(config)
        config = normalize_network_config({"wifi": {"subnet": "255.255.255.240"}})
        self.assertEqual(validate_network_config(config)["wifi"]["subnet"], "255.255.255.240")

    def test_rejects_invalid_wifi_password_and_gateway(self):
        config = normalize_network_config({"wifi": {"password": "12345"}})
        with self.assertRaises(ValueError):
            validate_network_config(config)
        config = normalize_network_config({"wifi": {"gateway": "192.168.5.1"}})
        with self.assertRaises(ValueError):
            validate_network_config(config)


if __name__ == "__main__":
    unittest.main()
