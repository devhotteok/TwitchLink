import os
import unittest
from unittest.mock import Mock, patch, call

from Services import DownloadSleepInhibitor as module


class DownloadSleepInhibitorTest(unittest.TestCase):
    def setUp(self):
        self.logger = Mock()
        self.inhibitor = module.DownloadSleepInhibitor(self.logger)

    @patch.object(module.sys, "platform", "win32")
    @patch.object(module, "_setExecutionState")
    def test_windows_restores_previous_thread_state(self, change):
        change.side_effect = [0x80000002, 0x80000001]
        for active in (False, True, True, False, False):
            self.inhibitor.setActive(active)
        self.assertEqual(change.call_args_list, [call(0x80000001), call(0x80000002)])

    @patch.object(module.sys, "platform", "win32")
    @patch.object(module, "_setExecutionState")
    def test_failed_request_can_be_retried(self, change):
        change.side_effect = [OSError("failed"), 0x80000000, 0x80000001]
        self.inhibitor.setActive(True)
        self.inhibitor.setActive(True)
        self.inhibitor.release()
        self.assertEqual(change.call_count, 3)
        self.logger.warning.assert_called_once()

    @patch.object(module.sys, "platform", "darwin")
    @patch.object(module.subprocess, "Popen")
    def test_mac_one_process_until_release(self, start):
        process = start.return_value
        process.poll.return_value = None
        self.inhibitor.setActive(True)
        self.inhibitor.setActive(True)
        self.assertEqual(start.call_args.args[0], ["/usr/bin/caffeinate", "-i", "-w", str(os.getpid())])
        start.assert_called_once()
        self.inhibitor.release()
        self.inhibitor.release()
        process.terminate.assert_called_once()
        process.wait.assert_called_once()

    @patch.object(module.sys, "platform", "darwin")
    @patch.object(module.subprocess, "Popen")
    def test_mac_clean_up_unresponsive_helper(self, start):
        process = start.return_value
        process.poll.return_value = None
        process.wait.side_effect = [module.subprocess.TimeoutExpired("caffeinate", 0.5), 0]
        self.inhibitor.setActive(True)
        self.inhibitor.release()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    @patch.object(module.sys, "platform", "darwin")
    @patch.object(module.subprocess, "Popen", side_effect=FileNotFoundError())
    def test_missing_caffeinate_does_not_interrupt_downloads(self, start):
        self.inhibitor.setActive(True)
        self.inhibitor.release()
        self.logger.warning.assert_called_once()
