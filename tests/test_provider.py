import json
import os
import subprocess
import unittest
from unittest.mock import patch

from backseat.provider import CodexProvider, LocalProvider, ProviderError, build_prompt


class ProviderTests(unittest.TestCase):
    def test_prompt_minimizes_data(self):
        prompt = build_prompt(
            {
                "text": "cat",
                "token": "private-key",
                "frame_path": "/private/f.png",
                "source": "/private/video",
            },
            [],
            True,
        )
        self.assertIn("cat", prompt)
        self.assertIn("spoilers", prompt)
        self.assertNotIn("private-key", prompt)
        self.assertNotIn("/private/", prompt)

    def test_common_secrets_redacted(self):
        result = build_prompt(
            {"text": "password: swordsword bearer AbCdEfGHiJkLmN0123"}, []
        )
        self.assertNotIn("swordsword", result)
        self.assertNotIn("AbCdEfGHiJkLmN0123", result)

    def test_hosted_disabled(self):
        with patch("backseat.provider.subprocess.run") as run:
            with self.assertRaises(ProviderError):
                CodexProvider().react({"text": "hello"}, [])
            run.assert_not_called()

    def test_api_key_signin_rejected(self):
        with (
            patch("backseat.provider.shutil.which", return_value="/usr/bin/codex"),
            patch(
                "backseat.provider.subprocess.run",
                return_value=subprocess.CompletedProcess(
                    [], 0, "Logged in with API key", ""
                ),
            ),
        ):
            self.assertFalse(CodexProvider(allow_hosted=True).status()["available"])

    def test_completed_structured_turn_and_flags(self):
        events = "\n".join(
            json.dumps(x)
            for x in [
                {
                    "type": "item.completed",
                    "item": {"type": "agent_message", "text": "A cat."},
                },
                {"type": "turn.completed"},
            ]
        )
        replies = [
            subprocess.CompletedProcess([], 0, "Logged in using ChatGPT", ""),
            subprocess.CompletedProcess([], 0, events, ""),
        ]
        with (
            patch("backseat.provider.shutil.which", return_value="/usr/bin/codex"),
            patch("backseat.provider.subprocess.run", side_effect=replies) as run,
            patch.dict(os.environ, {"OPENAI_API_KEY": "never"}),
        ):
            provider = CodexProvider(allow_hosted=True)
            self.assertEqual(provider.react({"text": "A cat"}, []), "A cat.")
            self.assertTrue(provider._verified)
            command = run.call_args.args[0]
            self.assertIn("--ephemeral", command)
            self.assertIn("read-only", command)
            self.assertNotIn("OPENAI_API_KEY", run.call_args.kwargs["env"])
            self.assertNotIn("A cat", " ".join(command))
            self.assertIn("A cat", run.call_args.kwargs["input"])

    def test_incomplete_turn_fails(self):
        replies = [
            subprocess.CompletedProcess([], 0, "Logged in using ChatGPT", ""),
            subprocess.CompletedProcess([], 0, '{"type":"turn.failed"}', ""),
        ]
        with (
            patch("backseat.provider.shutil.which", return_value="codex"),
            patch("backseat.provider.subprocess.run", side_effect=replies),
        ):
            with self.assertRaises(ProviderError):
                CodexProvider(allow_hosted=True).react({"text": "test"}, [])

    def test_local_requires_loopback(self):
        with self.assertRaises(ValueError):
            LocalProvider(endpoint="http://example.com")
        with self.assertRaises(ValueError):
            LocalProvider(endpoint="http://127.0.0.1:11434@example.invalid")

    def test_local_real_provider_contract(self):
        provider = LocalProvider(model="test:latest")
        with patch.object(
            provider,
            "_request",
            side_effect=[
                {"models": [{"name": "test:latest"}]},
                {"done": True, "response": "A local response."},
            ],
        ) as request:
            self.assertEqual(provider.react({"text": "cat"}, []), "A local response.")
            self.assertEqual(request.call_args.args[0], "/api/generate")
            self.assertTrue(provider._verified)

    def test_local_rejects_cloud_tag(self):
        self.assertFalse(LocalProvider(model="something-cloud").status()["available"])


if __name__ == "__main__":
    unittest.main()
