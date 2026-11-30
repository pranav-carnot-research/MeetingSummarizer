"""Tier metadata and enforcement at the API boundary."""
import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app
from config import settings

class TestingLimits(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        status = patch("main.update_job_status")
        status.start()
        self.addCleanup(status.stop)

    def test_unlimited_metadata(self):
        with patch.object(settings, 'DISABLE_TIER_LIMITS', True):
            for tier in self.client.get('/api/tiers').json().values():
                self.assertIsNone(tier['max_duration_sec'])
                self.assertIsNone(tier['max_size_mb'])

    def test_all_tiers_allow_oversize_and_long_audio_without_subscription(self):
        paths = []
        def processed(job, path, *args):
            paths.append(path)
        try:
            with patch.object(settings, 'DISABLE_TIER_LIMITS', True), patch.object(settings, 'FREE_TIER_MAX_SIZE_MB', 0), patch('main.get_audio_duration_seconds', return_value=20000), patch('main.process_audio_background', side_effect=processed):
                for tier in ['free', 'premium', 'premiere']:
                    r = self.client.post('/api/upload-audio', files={'file': ('test.wav', b'audio')}, data={'tier': tier, 'is_subscribed': 'false'})
                    self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(len(paths), 3)
        finally:
            for path in paths:
                os.unlink(path)

    def test_restoring_limits_rejects_premium_and_oversize(self):
        with patch.object(settings, 'DISABLE_TIER_LIMITS', False), patch.object(settings, 'FREE_TIER_MAX_SIZE_MB', 0):
            self.assertEqual(self.client.post('/api/upload-audio', files={'file': ('test.wav', b'audio')}, data={'tier': 'premium'}).status_code, 403)
            self.assertEqual(self.client.post('/api/upload-audio', files={'file': ('test.wav', b'audio')}, data={'tier': 'free'}).status_code, 400)
            self.assertEqual(self.client.get('/api/tiers').json()['free']['max_duration_sec'], settings.FREE_TIER_MAX_DURATION_SEC)

    def test_restoring_limits_rejects_long_audio(self):
        with patch.object(settings, 'DISABLE_TIER_LIMITS', False), patch('main.get_audio_duration_seconds', return_value=settings.FREE_TIER_MAX_DURATION_SEC + 1), patch('main.process_audio_background') as worker:
            self.assertEqual(self.client.post('/api/upload-audio', files={'file': ('test.wav', b'audio')}, data={'tier': 'free'}).status_code, 400)
