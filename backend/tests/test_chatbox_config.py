import os
import unittest
from unittest.mock import patch

from app.chatbox.config import ProviderEnvSpec, load_chatbox_config


class ChatboxConfigTest(unittest.TestCase):
    def _mock_dotenv_loader(self, values: dict[str, str]):
        """构造一个模拟的 dotenv 加载函数。

        使用场景：测试只想验证“配置层会不会自动读取 `.env` 以及覆盖规则对不对”时调用。
        实现效果：模拟 `load_dotenv(..., override=False)` 的行为，把假 `.env` 里的键值作为默认值注入 `os.environ`。
        """

        def fake_load_dotenv(*, dotenv_path, override):
            self.assertFalse(override)
            self.assertIsNotNone(dotenv_path)
            for key, value in values.items():
                if override or key not in os.environ:
                    os.environ[key] = value

        return fake_load_dotenv

    def test_openai_provider_reads_default_key_and_base_url(self):
        # 这条测试只关心“环境变量映射规则是否正确”，不希望被本地真实 backend/.env 干扰。
        with patch("app.chatbox.config._load_backend_dotenv"):
            with patch.dict(
                os.environ,
                {
                    "DEER_FLOW_LLM_PROVIDER": "openai",
                    "DEER_FLOW_LLM_MODEL": "gpt-4.1-mini",
                    "OPENAI_API_KEY": "openai-key",
                    "OPENAI_BASE_URL": "https://openai.example",
                },
                clear=True,
            ):
                config = load_chatbox_config()

        self.assertEqual(config.model_provider, "openai")
        self.assertEqual(config.api_key, "openai-key")
        self.assertEqual(config.base_url, "https://openai.example")
        self.assertEqual(config.provider_options, {})

    def test_anthropic_provider_reads_default_key_and_base_url(self):
        with patch("app.chatbox.config._load_backend_dotenv"):
            with patch.dict(
                os.environ,
                {
                    "DEER_FLOW_LLM_PROVIDER": "anthropic",
                    "DEER_FLOW_LLM_MODEL": "claude-3-7-sonnet-latest",
                    "ANTHROPIC_API_KEY": "anthropic-key",
                    "ANTHROPIC_BASE_URL": "https://anthropic.example",
                },
                clear=True,
            ):
                config = load_chatbox_config()

        self.assertEqual(config.model_provider, "anthropic")
        self.assertEqual(config.api_key, "anthropic-key")
        self.assertEqual(config.base_url, "https://anthropic.example")
        self.assertEqual(config.provider_options, {})

    def test_custom_provider_specs_override_env_names(self):
        custom_specs = {
            "custom": ProviderEnvSpec(
                api_key_env_names=("CUSTOM_LLM_KEY",),
                base_url_env_names=("CUSTOM_LLM_URL",),
                extra_option_env_names={"region": ("CUSTOM_LLM_REGION",)},
            )
        }

        with patch("app.chatbox.config._load_backend_dotenv"):
            with patch.dict(
                os.environ,
                {
                    "DEER_FLOW_LLM_PROVIDER": "custom",
                    "DEER_FLOW_LLM_MODEL": "custom-model",
                    "CUSTOM_LLM_KEY": "custom-key",
                    "CUSTOM_LLM_URL": "https://custom.example",
                    "CUSTOM_LLM_REGION": "cn-test-1",
                },
                clear=True,
            ):
                config = load_chatbox_config(custom_specs)

        self.assertEqual(config.model_provider, "custom")
        self.assertEqual(config.api_key, "custom-key")
        self.assertEqual(config.base_url, "https://custom.example")
        self.assertEqual(config.provider_options, {"region": "cn-test-1"})

    def test_backend_dotenv_provides_default_values(self):
        dotenv_values = {
            "DEER_FLOW_LLM_PROVIDER": "openai",
            "DEER_FLOW_LLM_MODEL": "gpt-4.1-mini",
            "OPENAI_API_KEY": "dotenv-key",
            "OPENAI_BASE_URL": "https://dotenv.example",
        }

        with patch(
            "app.chatbox.config.load_dotenv",
            side_effect=self._mock_dotenv_loader(dotenv_values),
        ):
            with patch.dict(os.environ, {}, clear=True):
                config = load_chatbox_config()

        self.assertEqual(config.model_provider, "openai")
        self.assertEqual(config.model, "gpt-4.1-mini")
        self.assertEqual(config.api_key, "dotenv-key")
        self.assertEqual(config.base_url, "https://dotenv.example")

    def test_os_environment_overrides_backend_dotenv(self):
        dotenv_values = {
            "DEER_FLOW_LLM_PROVIDER": "openai",
            "DEER_FLOW_LLM_MODEL": "gpt-4.1-mini",
            "OPENAI_API_KEY": "dotenv-key",
            "OPENAI_BASE_URL": "https://dotenv.example",
        }

        with patch(
            "app.chatbox.config.load_dotenv",
            side_effect=self._mock_dotenv_loader(dotenv_values),
        ):
            with patch.dict(
                os.environ,
                {
                    "OPENAI_API_KEY": "system-key",
                },
                clear=True,
            ):
                config = load_chatbox_config()

        self.assertEqual(config.api_key, "system-key")
        self.assertEqual(config.base_url, "https://dotenv.example")
        self.assertEqual(config.model, "gpt-4.1-mini")


if __name__ == "__main__":
    unittest.main()
