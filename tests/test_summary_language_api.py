"""Check that UI output-language choices reach the summary worker."""
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from main import app


class SummaryLanguageAPI(unittest.TestCase):
    def test_language_choices_reach_worker(self):
        client = TestClient(app)
        cases = [
            ({'summary_language': 'en', 'detected_audio_language': 'hi'}, 'en'),
            ({'summary_language': 'same_as_meeting', 'detected_audio_language': 'hi'}, 'hi'),
            ({'language': 'fr'}, 'fr'),
            ({}, None),
        ]
        for fields, expected in cases:
            with self.subTest(fields=fields), patch('main.update_job_status'), patch('main.summarize_background') as worker:
                response = client.post('/api/summarize', json={'transcript': 'Short text', **fields})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(worker.call_args.args[3], expected)

    def test_invalid_choice_does_not_create_job(self):
        with patch('main.update_job_status') as status, patch('main.summarize_background') as worker:
            response = TestClient(app).post('/api/summarize', json={
                'transcript': 'Short text', 'summary_language': 'invalid',
            })
            self.assertEqual(response.status_code, 422)
            status.assert_not_called()
            worker.assert_not_called()
