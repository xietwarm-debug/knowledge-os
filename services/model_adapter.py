"""Model adapters: local LLM endpoints and the remote gateway share one protocol.

`Vault.propose(note_id, (client, model_id))` only needs `client.ask(model, prompt, cap)`
returning `{'answer': text}`. That lets a local Ollama / llama.cpp / vLLM endpoint be
used instead of a paid proxy without touching the classification or the gates.

No key is required for a loopback endpoint; remote endpoints still need one and are
only ever reached for synthetic notes (privacy gate lives in RemoteGate.build).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

LOOPBACK = ('127.0.0.1', 'localhost', '::1', '0.0.0.0')


class ModelAdapterError(RuntimeError):
    pass


def is_loopback(base_url: str) -> bool:
    from urllib.parse import urlparse
    host = urlparse(base_url).hostname or ''
    return host in LOOPBACK


def http_transport(url, payload, timeout=120, headers=None):
    """POST JSON and return the decoded response body."""
    body = json.dumps(payload, ensure_ascii=False).encode('utf-8')
    request = urllib.request.Request(url, data=body, method='POST')
    request.add_header('Content-Type', 'application/json')
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        raise ModelAdapterError(f'HTTP {exc.code} from {url}') from None
    except (urllib.error.URLError, OSError) as exc:
        raise ModelAdapterError(f'cannot reach {url}: {exc}') from None
    except ValueError:
        raise ModelAdapterError(f'non-JSON response from {url}') from None


class LocalModelClient:
    """OpenAI-compatible or Ollama-native local endpoint.

    `transport` is injected in tests so the adapter can be exercised without a
    running model.
    """

    def __init__(self, base_url, model, flavor='openai', transport=None, timeout=120, key=None):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.flavor = flavor
        self.transport = transport or http_transport
        self.timeout = timeout
        self.key = key
        if not is_loopback(self.base_url) and not key:
            raise ModelAdapterError(
                'A non-loopback endpoint needs an explicit key; refusing to guess one.')

    def _url(self):
        if self.flavor == 'ollama':
            return f'{self.base_url}/api/chat'
        return f'{self.base_url}/v1/chat/completions'

    def _payload(self, prompt, cap):
        if self.flavor == 'ollama':
            return {'model': self.model, 'stream': False,
                    'options': {'num_predict': cap or 1200},
                    'messages': [{'role': 'user', 'content': prompt}]}
        return {'model': self.model, 'temperature': 0,
                'max_tokens': cap or 1200,
                'messages': [{'role': 'user', 'content': prompt}]}

    def ask(self, model, prompt, cap=None):
        headers = {'Authorization': f'Bearer {self.key}'} if self.key else {}
        data = self.transport(self._url(), self._payload(prompt, cap),
                              timeout=self.timeout, headers=headers)
        text = self._extract(data)
        if not isinstance(text, str) or not text.strip():
            raise ModelAdapterError('the model returned no text')
        return {'answer': text}

    @staticmethod
    def _extract(data):
        if not isinstance(data, dict):
            raise ModelAdapterError('unexpected response shape')
        if 'message' in data and isinstance(data['message'], dict):
            return data['message'].get('content')          # ollama /api/chat
        if 'choices' in data and data['choices']:
            choice = data['choices'][0]
            if isinstance(choice.get('message'), dict):
                return choice['message'].get('content')    # openai-compatible
            return choice.get('text')
        if 'response' in data:
            return data['response']                        # ollama /api/generate
        raise ModelAdapterError('no completion field in the response')


def load_config(root='.'):
    """Read config/models.local.json when present; it is git-ignored."""
    path = Path(root) / 'config' / 'models.local.json'
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except ValueError:
        return None


def build_client(config):
    """Return (client, model_id) for a local or remote configuration, or None."""
    if not config:
        return None
    local = config.get('local_model')
    if local and local.get('base_url') and local.get('model'):
        client = LocalModelClient(local['base_url'], local['model'],
                                  flavor=local.get('flavor', 'openai'),
                                  key=local.get('key'))
        return client, local['model']
    remote = config.get('base_url')
    if remote and config.get('models'):
        from tools.gateway import Client, secret  # local reverse proxy
        return Client(config, secret()), config['models'].get('deepseek-flash')
    return None
