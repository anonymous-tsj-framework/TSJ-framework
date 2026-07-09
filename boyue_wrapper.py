import requests
import json
import os
from typing import Dict, List, Optional
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

class BoyueAPI:
    """
    Enhanced API interface wrapper (Boyue AI Service)
    Integrated features:
    1. Automatic Streaming — core solution for 502/Zero Sized Reply issues
    2. Session connection reuse — improves concurrent efficiency
    3. Automatic retry mechanism — handles network instability
    """

    def __init__(self,
                 api_key: Optional[str] = None,
                 base_url: Optional[str] = None,
                 model_version: str = "gpt-4o-mini",
                 timeout: int = 900,
                 max_retries: int = 3):

        self.api_key = api_key or os.getenv("BOYUE_API_KEY")
        if not self.api_key:
            raise ValueError("API key must be provided via BOYUE_API_KEY or the api_key argument")

        base_url = base_url or os.getenv("BOYUE_BASE_URL", "https://api.openai.com/v1")
        base_url = base_url.strip().rstrip('/')
        if not base_url.endswith('/v1'):
            base_url = base_url + '/v1'
        self.endpoint = f"{base_url}/chat/completions"

        self.model_version = model_version
        self.timeout = timeout

        self.session = requests.Session()
        retry_strategy = Retry(
            total=max_retries,
            backoff_factor=1,
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["POST"]
        )
        adapter = HTTPAdapter(max_retries=retry_strategy)
        self.session.mount("http://", adapter)
        self.session.mount("https://", adapter)

    def generate(self,
                 messages: List[Dict],
                 stream: bool = True,
                 max_tokens: int = 4096,
                 temperature: float = 0.7,
                 **kwargs) -> str:
        """
        Generate a reply.
        :param stream: Default True. Internally handles streaming data and returns a complete string.
                       This effectively keeps the connection alive to prevent proxy timeout.
        """

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }

        payload = {
            "model": self.model_version,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": stream,
            **kwargs
        }

        try:
            response = self.session.post(
                self.endpoint,
                headers=headers,
                json=payload,
                timeout=self.timeout,
                stream=stream
            )

            if response.status_code != 200:
                self._handle_error(response)

            if stream:
                return self._handle_stream_response(response)
            else:
                return self._parse_json_response(response)

        except Exception as e:
            context = (
                f"Endpoint: {self.endpoint}\n"
                f"Model: {self.model_version}\n"
                f"Stream: {stream}\n"
                f"Payload: {json.dumps(payload, ensure_ascii=False)[:200]}..."
            )
            raise Exception(f"{str(e)}\n---\nContext:\n{context}") from e

    def _handle_error(self, response):
        """Handle non-200 errors."""
        try:
            error_detail = response.json()
        except:
            error_detail = response.text
        raise Exception(f"API request failed with status {response.status_code}: {error_detail}")

    def _parse_json_response(self, response) -> str:
        """Handle non-streaming response."""
        data = response.json()
        if "choices" not in data or not data["choices"]:
            raise Exception(f"Invalid format: {data}")
        return data["choices"][0]["message"]["content"].strip()

    def _handle_stream_response(self, response) -> str:
        """
        Handle streaming response: receive chunks and concatenate into a complete string.
        """
        collected_content = []

        for line in response.iter_lines():
            if line:
                decoded_line = line.decode('utf-8').strip()
                if decoded_line.startswith("data: "):
                    json_str = decoded_line[6:]
                    if json_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(json_str)
                        if "choices" in chunk and len(chunk["choices"]) > 0:
                            delta = chunk["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                collected_content.append(content)
                    except json.JSONDecodeError:
                        continue

        full_text = "".join(collected_content)
        if not full_text:
            raise Exception("Stream finished but received no content (Empty Reply).")
        return full_text

# ==========================================
# Test Code
# ==========================================
if __name__ == "__main__":
    bot = BoyueAPI(model_version="qwen3-235b-a22b")

    messages = [
        {"role": "user", "content": "Hello, please say one sentence to confirm you're working normally."}
    ]

    print("Requesting (streaming mode)...")
    try:
        result = bot.generate(messages)
        print("\n--- Success ---")
        print(result)
    except Exception as e:
        print(f"\nRequest error: {e}")
