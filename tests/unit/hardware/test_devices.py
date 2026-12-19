import unittest
from unittest.mock import Mock

from hardwarelab.hardware import Devices, raspberry_pi, select_devices


class DeviceTests(unittest.TestCase):
    def test_default_and_invalid_modes_leave_pi_factory_idle(self):
        factory = Mock()
        simulation = Devices(Mock(), Mock())
        self.assertIs(select_devices(simulation, open_pi=factory), simulation)
        with self.assertRaises(ValueError):
            select_devices(simulation, mode="pi", open_pi=factory)
        with self.assertRaises(ValueError):
            select_devices(simulation, mode="raspberry-pi")
        with self.assertRaises(ValueError):
            select_devices(simulation, mode="raspberry-pi", open_pi=factory)
        factory.assert_not_called()

    def test_explicit_binding(self):
        reader, driver = Mock(), Mock()
        factory = Mock(side_effect=lambda: raspberry_pi(reader, driver))
        devices = select_devices(
            Devices(Mock(), Mock()), mode="raspberry-pi", open_pi=factory, manually_validated=True
        )
        factory.assert_called_once_with()
        reader.read_credential.assert_not_called()
        driver.deliver.assert_not_called()
        self.assertIs(devices.read_credential(), reader.read_credential.return_value)
        self.assertIs(devices.deliver("r", Mock()), driver.deliver.return_value)
